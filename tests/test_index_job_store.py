"""Persisted job store: GET /jobs/{job_id} keeps working after a server restart (Milestone 07)."""

import threading
from pathlib import Path

from app.schemas.chunk import IndexResponse
from app.schemas.jobs import JobStatus
from app.services.index_jobs import IndexJobManager, JobFailure


def _result(name: str = "a.docx") -> IndexResponse:
    return IndexResponse(
        document_id=f"doc_{name}", filename=name, total_segments=2, total_chunks=3,
        vector_dimension=1024, processing_time_ms=12.5, collection_name="test",
    )


def test_finished_jobs_are_still_reported_after_a_restart(tmp_path: Path):
    store = str(tmp_path / "jobs.sqlite3")
    first = IndexJobManager(store_path=store)
    ok = first.submit("a.docx", lambda on_stage: _result("a.docx"))

    def reject(on_stage):
        raise JobFailure(415, "Unsupported file format '.txt'.")

    bad = first.submit("b.txt", reject)
    assert first.wait(ok.job_id, 10) and first.wait(bad.job_id, 10)
    first.shutdown()

    restarted = IndexJobManager(store_path=store)
    done = restarted.get(ok.job_id)
    assert done.status == JobStatus.SUCCEEDED
    assert done.result == _result("a.docx")
    assert done.stage == "done" and done.finished_at is not None
    failed = restarted.get(bad.job_id)
    assert failed.status == JobStatus.FAILED
    assert (failed.error.status_code, failed.error.detail) == (415, "Unsupported file format '.txt'.")


def test_jobs_cut_off_by_a_restart_are_reported_failed_instead_of_forgotten(tmp_path: Path):
    store = str(tmp_path / "jobs.sqlite3")
    first = IndexJobManager(store_path=store)
    started, release = threading.Event(), threading.Event()

    def slow(on_stage):
        on_stage("parsing")
        started.set()
        release.wait(10)
        return _result()

    running = first.submit("scan.pdf", slow)
    queued = first.submit("next.docx", lambda on_stage: _result("next.docx"))
    assert started.wait(10)

    # A new process starts while the old one was mid-job (the old worker is simply never heard from again)
    restarted = IndexJobManager(store_path=store)
    for job_id in (running.job_id, queued.job_id):
        job = restarted.get(job_id)
        assert job.status == JobStatus.FAILED
        assert job.error.status_code == 503
        assert "restart" in job.error.detail
        assert job.finished_at is not None
    assert restarted.pending_count() == 0

    release.set()
    first.shutdown()


def test_history_limit_also_applies_to_the_stored_jobs(tmp_path: Path):
    store = str(tmp_path / "jobs.sqlite3")
    first = IndexJobManager(history_size=1, store_path=store)
    old = first.submit("old.docx", lambda on_stage: _result("old.docx"))
    first.wait(old.job_id, 10)
    new = first.submit("new.docx", lambda on_stage: _result("new.docx"))
    first.wait(new.job_id, 10)
    first.shutdown()

    restarted = IndexJobManager(history_size=1, store_path=store)
    assert restarted.get(old.job_id) is None
    assert restarted.get(new.job_id).status == JobStatus.SUCCEEDED


def test_an_empty_store_path_keeps_jobs_in_memory_only(tmp_path: Path, monkeypatch):
    monkeypatch.chdir(tmp_path)
    first = IndexJobManager(store_path="")
    job = first.submit("a.docx", lambda on_stage: _result())
    first.wait(job.job_id, 10)
    first.shutdown()

    assert list(tmp_path.iterdir()) == []
    assert IndexJobManager(store_path="").get(job.job_id) is None


def test_an_unreadable_store_is_kept_aside_and_the_server_still_starts(tmp_path: Path):
    store = tmp_path / "jobs.sqlite3"
    store.write_bytes(b"this is not a sqlite database" * 50)

    manager = IndexJobManager(store_path=str(store))
    job = manager.submit("a.docx", lambda on_stage: _result())
    assert manager.wait(job.job_id, 10)
    manager.shutdown()

    assert (tmp_path / "jobs.sqlite3.corrupt").read_bytes().startswith(b"this is not a sqlite database")
    assert IndexJobManager(store_path=str(store)).get(job.job_id).status == JobStatus.SUCCEEDED


def test_tests_never_write_jobs_to_the_real_data_folder():
    # conftest points the default store at a temporary folder for the whole test session
    from app.core.config import settings

    assert "pytest" in settings.INDEX_JOB_STORE_PATH or settings.INDEX_JOB_STORE_PATH == ""
