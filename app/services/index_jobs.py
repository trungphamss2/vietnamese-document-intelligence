"""In-process background job queue for document indexing (Milestone 07).

One worker thread runs jobs in submission order: OCR (PaddleOCR) is not thread-safe and embedding shares
one 6 GB GPU, so running indexing jobs in parallel would not be faster. The queue is bounded so uploads
cannot pile up in memory (each pending job holds its file, up to MAX_FILE_SIZE_BYTES).

Job states are mirrored to a SQLite file (INDEX_JOB_STORE_PATH) so GET /jobs/{job_id} keeps answering
after a restart. The uploaded file of a job only lives in memory, so a job that a restart cut off cannot be
resumed: it is reported failed (503) and the document must be uploaded again. The manager only depends on
a callable per job, so it can later be replaced by an external queue (Celery/Redis) behind the same API.
"""

import logging
import queue
import sqlite3
import threading
import time
import uuid
from collections import OrderedDict
from dataclasses import dataclass, field
from datetime import datetime, timezone
from pathlib import Path
from typing import Callable, List, Optional

from app.core.config import settings
from app.core.metrics import INDEX_JOB_DURATION, INDEX_JOBS_FINISHED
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


RESTART_DETAIL = "The server restarted before this job finished; upload the document again."


class _JobStore:
    """SQLite copy of the job states. Not thread-safe by itself: the manager's lock serialises every call."""

    def __init__(self, path: str) -> None:
        Path(path).parent.mkdir(parents=True, exist_ok=True)
        try:
            self._db = self._open(path)
        except sqlite3.DatabaseError:
            # Keep the damaged file for inspection instead of overwriting it
            corrupt = Path(path).with_suffix(Path(path).suffix + ".corrupt")
            logger.warning("Job store %s is unreadable; moved to %s and starting empty", path, corrupt)
            Path(path).replace(corrupt)
            self._db = self._open(path)

    @staticmethod
    def _open(path: str) -> sqlite3.Connection:
        db = sqlite3.connect(path, check_same_thread=False)
        try:
            db.execute(
                "CREATE TABLE IF NOT EXISTS jobs "
                "(seq INTEGER PRIMARY KEY AUTOINCREMENT, job_id TEXT UNIQUE NOT NULL, data TEXT NOT NULL)"
            )
            db.execute("SELECT COUNT(*) FROM jobs").fetchone()  # fails here if the file is not a database
            db.commit()
        except sqlite3.DatabaseError:
            db.close()  # Windows cannot rename the file while it is open
            raise
        return db

    def save(self, state: IndexJobResponse) -> None:
        self._db.execute(
            "INSERT INTO jobs (job_id, data) VALUES (?, ?) ON CONFLICT(job_id) DO UPDATE SET data = excluded.data",
            (state.job_id, state.model_dump_json()),
        )
        self._db.commit()

    def delete(self, job_ids: List[str]) -> None:
        self._db.executemany("DELETE FROM jobs WHERE job_id = ?", [(j,) for j in job_ids])
        self._db.commit()

    def load(self) -> List[IndexJobResponse]:
        rows = self._db.execute("SELECT data FROM jobs ORDER BY seq").fetchall()
        return [IndexJobResponse.model_validate_json(data) for (data,) in rows]


class IndexJobManager:
    """Bounded FIFO of indexing jobs run by one background worker thread."""

    def __init__(
        self,
        max_pending: Optional[int] = None,
        history_size: Optional[int] = None,
        store_path: Optional[str] = None,
    ) -> None:
        self.max_pending = settings.INDEX_JOB_MAX_PENDING if max_pending is None else max_pending
        self.history_size = settings.INDEX_JOB_HISTORY if history_size is None else history_size
        self._jobs: "OrderedDict[str, _Job]" = OrderedDict()
        self._lock = threading.Lock()
        self._queue: "queue.Queue[Optional[str]]" = queue.Queue()
        self._worker: Optional[threading.Thread] = None
        path = settings.INDEX_JOB_STORE_PATH if store_path is None else store_path
        self._store: Optional[_JobStore] = _JobStore(path) if path else None
        if self._store is not None:
            with self._lock:
                self._restore_locked()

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
            self._persist_locked(job)
            self._ensure_worker_locked()
            snapshot = self._snapshot_locked(job)
        self._queue.put(job.job_id)
        return snapshot

    def get(self, job_id: str) -> Optional[IndexJobResponse]:
        with self._lock:
            job = self._jobs.get(job_id)
            return self._snapshot_locked(job) if job else None

    def recent(self, limit: int = 50) -> List[IndexJobResponse]:
        """The newest jobs first (queued, running and the finished ones still in the history)."""
        with self._lock:
            jobs = list(self._jobs.values())[::-1][: max(0, limit)]
            return [self._snapshot_locked(job) for job in jobs]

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

    def _persist_locked(self, job: _Job) -> None:
        if self._store is None:
            return
        try:
            self._store.save(self._snapshot_locked(job).model_copy(update={"queue_position": None}))
        except sqlite3.Error:
            # The job itself still runs and is reported from memory; only the copy on disk is behind
            logger.exception("Could not save indexing job %s to the job store", job.job_id)

    def _restore_locked(self) -> None:
        """Load the stored jobs; those a restart cut off (queued or running) can only be reported failed."""
        for state in self._store.load():
            job = _Job(
                job_id=state.job_id, filename=state.filename, work=None, status=state.status, stage=state.stage,
                created_at=state.created_at, started_at=state.started_at, finished_at=state.finished_at,
                result=state.result, error=state.error,
            )
            if job.status in (JobStatus.QUEUED, JobStatus.RUNNING):
                job.status = JobStatus.FAILED
                job.stage = "done"
                job.finished_at = datetime.now(timezone.utc)
                job.error = JobError(status_code=503, detail=RESTART_DETAIL)
                self._persist_locked(job)
            job.done.set()
            self._jobs[job.job_id] = job
        self._trim_history_locked()

    def _set_stage(self, job: _Job, stage: str) -> None:
        with self._lock:
            job.stage = stage
            self._persist_locked(job)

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
                self._persist_locked(job)
                work = job.work
            started = time.perf_counter()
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
                self._persist_locked(job)
                self._trim_history_locked()
            INDEX_JOBS_FINISHED.labels(outcome[0].value).inc()
            INDEX_JOB_DURATION.observe(time.perf_counter() - started)
            job.done.set()

    def _trim_history_locked(self) -> None:
        finished = [j for j in self._jobs.values() if j.status in (JobStatus.SUCCEEDED, JobStatus.FAILED)]
        dropped = [old.job_id for old in finished[: max(0, len(finished) - self.history_size)]]
        for job_id in dropped:
            del self._jobs[job_id]
        if dropped and self._store is not None:
            try:
                self._store.delete(dropped)
            except sqlite3.Error:
                logger.exception("Could not remove old indexing jobs from the job store")


_MANAGER: Optional[IndexJobManager] = None
_MANAGER_LOCK = threading.Lock()


def current_manager() -> Optional[IndexJobManager]:
    """The process-wide job manager if one was created, without creating it."""
    return _MANAGER


def get_index_job_manager() -> IndexJobManager:
    """FastAPI dependency: the process-wide job manager (created on first use)."""
    global _MANAGER
    if _MANAGER is None:
        with _MANAGER_LOCK:
            if _MANAGER is None:
                _MANAGER = IndexJobManager()
    return _MANAGER
