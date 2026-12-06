"""In-process background job queue for document indexing (Milestone 07).

One worker thread runs jobs in submission order: OCR (PaddleOCR) is not thread-safe and embedding shares
one 6 GB GPU, so running indexing jobs in parallel would not be faster. The queue is bounded so uploads
cannot pile up in memory (each pending job holds its file, up to MAX_FILE_SIZE_BYTES).

Jobs are kept in memory: a restart loses queued and finished jobs. The manager only depends on a
callable per job, so it can later be replaced by an external queue (Celery/Redis) behind the same API.
"""

import logging
import queue
import threading
import uuid
from collections import OrderedDict
from dataclasses import dataclass, field
from datetime import datetime, timezone
from typing import Callable, Optional

from app.core.config import settings
from app.schemas.chunk import IndexResponse
from app.schemas.jobs import IndexJobResponse, JobError, JobStatus

logger = logging.getLogger(__name__)

StageCallback = Callable[[str], None]
JobWork = Callable[[StageCallback], IndexResponse]


class JobQueueFullError(Exception):
    """Raised by submit() when INDEX_JOB_MAX_PENDING jobs are already waiting."""


class JobFailure(Exception):
    """Raised by job work to fail the job with an HTTP status and message."""

    def __init__(self, status_code: int, detail: str) -> None:
        super().__init__(detail)
        self.status_code = status_code
        self.detail = detail


@dataclass
class _Job:
    job_id: str
    filename: str
    work: Optional[JobWork]
    status: JobStatus = JobStatus.QUEUED
    stage: Optional[str] = None
    created_at: datetime = field(default_factory=lambda: datetime.now(timezone.utc))
    started_at: Optional[datetime] = None
    finished_at: Optional[datetime] = None
    result: Optional[IndexResponse] = None
    error: Optional[JobError] = None
    done: threading.Event = field(default_factory=threading.Event)


class IndexJobManager:
    """Bounded FIFO of indexing jobs run by one background worker thread."""

    def __init__(self, max_pending: Optional[int] = None, history_size: Optional[int] = None) -> None:
        self.max_pending = settings.INDEX_JOB_MAX_PENDING if max_pending is None else max_pending
        self.history_size = settings.INDEX_JOB_HISTORY if history_size is None else history_size
        self._jobs: "OrderedDict[str, _Job]" = OrderedDict()
        self._lock = threading.Lock()
        self._queue: "queue.Queue[Optional[str]]" = queue.Queue()
        self._worker: Optional[threading.Thread] = None

    # ----- public API -----

    def submit(self, filename: str, work: JobWork) -> IndexJobResponse:
        """Queue a job and return its initial state; raise JobQueueFullError when the queue is full."""
        with self._lock:
            if self._pending_locked() >= self.max_pending:
                raise JobQueueFullError(
                    f"{self.max_pending} indexing jobs are already waiting; try again when some have finished."
                )
            job = _Job(job_id=uuid.uuid4().hex, filename=filename, work=work)
            self._jobs[job.job_id] = job
            self._ensure_worker_locked()
            snapshot = self._snapshot_locked(job)
        self._queue.put(job.job_id)
        return snapshot

    def get(self, job_id: str) -> Optional[IndexJobResponse]:
        with self._lock:
            job = self._jobs.get(job_id)
            return self._snapshot_locked(job) if job else None

    def pending_count(self) -> int:
        with self._lock:
            return self._pending_locked()

    def wait(self, job_id: str, timeout: Optional[float] = None) -> bool:
        """Block until the job has finished (for tests and scripts); False on timeout or unknown job."""
        with self._lock:
            job = self._jobs.get(job_id)
        return job.done.wait(timeout) if job else False

    def shutdown(self, timeout: float = 30.0) -> None:
        """Stop the worker after the jobs already queued."""
        with self._lock:
            worker = self._worker
        if worker is not None:
            self._queue.put(None)
            worker.join(timeout)

    # ----- internals -----

    def _pending_locked(self) -> int:
        return sum(1 for j in self._jobs.values() if j.status == JobStatus.QUEUED)

    def _ensure_worker_locked(self) -> None:
        if self._worker is None or not self._worker.is_alive():
            self._worker = threading.Thread(target=self._run, name="index-job-worker", daemon=True)
            self._worker.start()

    def _snapshot_locked(self, job: _Job) -> IndexJobResponse:
        position = None
        if job.status == JobStatus.QUEUED:
            queued = [j for j in self._jobs.values() if j.status == JobStatus.QUEUED]
            position = next(i for i, j in enumerate(queued) if j.job_id == job.job_id)
        return IndexJobResponse(
            job_id=job.job_id,
            filename=job.filename,
            status=job.status,
            stage=job.stage,
            queue_position=position,
            created_at=job.created_at,
            started_at=job.started_at,
            finished_at=job.finished_at,
            result=job.result,
            error=job.error,
        )

    def _set_stage(self, job: _Job, stage: str) -> None:
        with self._lock:
            job.stage = stage

    def _run(self) -> None:
        while True:
            job_id = self._queue.get()
            if job_id is None:
                return
            with self._lock:
                job = self._jobs.get(job_id)
                if job is None or job.work is None:
                    continue
                job.status = JobStatus.RUNNING
                job.started_at = datetime.now(timezone.utc)
                work = job.work
            try:
                result = work(lambda stage: self._set_stage(job, stage))
                outcome = (JobStatus.SUCCEEDED, result, None)
            except JobFailure as exc:
                outcome = (JobStatus.FAILED, None, JobError(status_code=exc.status_code, detail=exc.detail))
            except Exception:  # never let one job kill the worker
                logger.exception("Indexing job %s (%s) crashed", job.job_id, job.filename)
                outcome = (
                    JobStatus.FAILED,
                    None,
                    JobError(status_code=500, detail="Unexpected error while indexing the document."),
                )
            with self._lock:
                job.status, job.result, job.error = outcome
                job.stage = "done"
                job.finished_at = datetime.now(timezone.utc)
                job.work = None  # release the uploaded file
                self._trim_history_locked()
            job.done.set()

    def _trim_history_locked(self) -> None:
        finished = [j for j in self._jobs.values() if j.status in (JobStatus.SUCCEEDED, JobStatus.FAILED)]
        for old in finished[: max(0, len(finished) - self.history_size)]:
            del self._jobs[old.job_id]


_MANAGER: Optional[IndexJobManager] = None
_MANAGER_LOCK = threading.Lock()


def get_index_job_manager() -> IndexJobManager:
    """FastAPI dependency: the process-wide job manager (created on first use)."""
    global _MANAGER
    if _MANAGER is None:
        with _MANAGER_LOCK:
            if _MANAGER is None:
                _MANAGER = IndexJobManager()
    return _MANAGER
