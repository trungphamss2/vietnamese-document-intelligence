"""Prometheus metrics at GET /metrics (Milestone 08)."""

import re

from fastapi.testclient import TestClient

from app.core.config import settings
from app.main import app
from app.services.index_jobs import IndexJobManager, JobFailure

client = TestClient(app)


def _sample(text: str, name: str, **labels) -> float:
    """Value of one sample in the Prometheus text format; 0 when the series does not exist yet."""
    for line in text.splitlines():
        match = re.fullmatch(re.escape(name) + r"\{(.*)\} (\S+)", line)
        if match and dict(re.findall(r'(\w+)="([^"]*)"', match.group(1))) == labels:
            return float(match.group(2))
    return 0.0


def _scrape() -> str:
    response = client.get("/metrics")
    assert response.status_code == 200
    assert response.headers["content-type"].startswith("text/plain")
    return response.text


def test_requests_are_counted_by_route_template_not_by_raw_path():
    before = _scrape()
    client.get("/health")
    client.get("/jobs/0123456789abcdef")  # 404: unknown job
    after = _scrape()

    health = dict(method="GET", route="/health", status="200")
    assert _sample(after, "vietdoc_http_requests_total", **health) == _sample(before, "vietdoc_http_requests_total", **health) + 1
    job = dict(method="GET", route="/jobs/{job_id}", status="404")
    assert _sample(after, "vietdoc_http_requests_total", **job) == _sample(before, "vietdoc_http_requests_total", **job) + 1
    assert "0123456789abcdef" not in after  # ids never become labels (unbounded series)
    assert _sample(after, "vietdoc_http_request_duration_seconds_count", method="GET", route="/health") >= 1


def test_unknown_paths_share_one_label_and_web_ui_files_count_under_their_mount():
    client.get("/no/such/page/12345")
    client.get("/ui/style.css")
    text = _scrape()
    assert _sample(text, "vietdoc_http_requests_total", method="GET", route="unmatched", status="404") >= 1
    assert _sample(text, "vietdoc_http_requests_total", method="GET", route="/ui", status="200") >= 1
    assert "/no/such/page" not in text and "style.css" not in text


def test_finished_indexing_jobs_are_counted_by_outcome():
    before = _scrape()
    manager = IndexJobManager(max_pending=5, history_size=10, store_path="")
    try:
        ok = manager.submit("a.docx", lambda report: {"total_chunks": 1})

        def broken(report):
            raise JobFailure(422, "Cannot open document")

        failed = manager.submit("b.pdf", broken)
        assert manager.wait(ok.job_id, 10) and manager.wait(failed.job_id, 10)
    finally:
        manager.shutdown()
    after = _scrape()
    for status in ("succeeded", "failed"):
        assert _sample(after, "vietdoc_index_jobs_finished_total", status=status) == _sample(before, "vietdoc_index_jobs_finished_total", status=status) + 1


def test_metrics_need_the_api_key_like_every_other_route(monkeypatch):
    monkeypatch.setattr(settings, "API_KEY", "secret-key")
    assert client.get("/metrics").status_code == 401
    assert client.get("/metrics", headers={"X-API-Key": "secret-key"}).status_code == 200


def test_metrics_can_be_switched_off(monkeypatch):
    monkeypatch.setattr(settings, "METRICS_ENABLED", False)
    assert client.get("/metrics").status_code == 404

