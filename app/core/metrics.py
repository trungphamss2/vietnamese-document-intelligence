"""Prometheus metrics (Milestone 08), served at GET /metrics.

The metrics live in a private registry, so importing the app more than once (tests, reload) never
registers a series twice. Labels only take bounded values: the route *template* (``/jobs/{job_id}``,
never the job id itself), the HTTP method and status, and a job outcome.
"""

import time

from prometheus_client import CONTENT_TYPE_LATEST, CollectorRegistry, Counter, Gauge, Histogram, generate_latest

from app.core.config import settings

REGISTRY = CollectorRegistry(auto_describe=True)

HTTP_REQUESTS = Counter(
    "vietdoc_http_requests_total",
    "HTTP requests handled, by method, route template and status code.",
    ["method", "route", "status"],
    registry=REGISTRY,
)
HTTP_LATENCY = Histogram(
    "vietdoc_http_request_duration_seconds",
    "Time to handle an HTTP request, by method and route template.",
    ["method", "route"],
    # RAG answers take 10-50 s and Cloudflare cuts requests at ~100 s, so the buckets reach that far
    buckets=(0.05, 0.1, 0.25, 0.5, 1, 2.5, 5, 10, 20, 30, 60, 100),
    registry=REGISTRY,
)
INDEX_JOBS_FINISHED = Counter(
    "vietdoc_index_jobs_finished_total",
    "Background indexing jobs that finished, by outcome (succeeded or failed).",
    ["status"],
    registry=REGISTRY,
)
INDEX_JOB_DURATION = Histogram(
    "vietdoc_index_job_duration_seconds",
    "Time a background indexing job ran (parsing, OCR, chunking, embedding, storing).",
    buckets=(1, 5, 10, 30, 60, 120, 300, 600, 1200, 1800),
    registry=REGISTRY,
)
INDEX_JOBS_PENDING = Gauge(
    "vietdoc_index_jobs_pending",
    "Background indexing jobs queued or running.",
    registry=REGISTRY,
)

UNMATCHED_ROUTE = "unmatched"


class MetricsMiddleware:
    """ASGI middleware counting requests and their duration by route template."""

    def __init__(self, app) -> None:
        self.app = app

    async def __call__(self, scope, receive, send) -> None:
        if scope["type"] != "http" or not settings.METRICS_ENABLED:
            await self.app(scope, receive, send)
            return
        started = time.perf_counter()
        root_path = scope.get("root_path", "")
        status = {"code": 500}  # an exception escaping the app is reported as a 500

        async def send_and_record_status(message) -> None:
            if message["type"] == "http.response.start":
                status["code"] = message["status"]
            await send(message)

        try:
            await self.app(scope, receive, send_and_record_status)
        finally:
            route = scope.get("route")  # set by the router once an API route matched
            template = getattr(route, "path", None)
            if template is None and scope.get("root_path", "") != root_path:
                template = scope["root_path"][len(root_path):]  # a mount (the /ui files) extends root_path
            template = template or UNMATCHED_ROUTE
            method = scope.get("method", "")
            HTTP_REQUESTS.labels(method, template, str(status["code"])).inc()
            HTTP_LATENCY.labels(method, template).observe(time.perf_counter() - started)


def render_latest(pending_jobs: int) -> tuple:
    """The metrics in the Prometheus text format, with the job queue length read at scrape time."""
    INDEX_JOBS_PENDING.set(pending_jobs)
    return generate_latest(REGISTRY), CONTENT_TYPE_LATEST
