from __future__ import annotations

try:
    from prometheus_client import Counter, Histogram, generate_latest
except Exception:  # pragma: no cover
    Counter = Histogram = None


if Counter:
    retrieve_requests_total = Counter("retrieve_requests_total", "Total retrieve requests")
    context_requests_total = Counter("context_requests_total", "Total context requests")
    ingest_files_total = Counter("ingest_files_total", "Total ingested files")
    ingest_errors_total = Counter("ingest_errors_total", "Total ingest errors")
    cache_hit_total = Counter("cache_hit_total", "Total cache hits")
    cache_miss_total = Counter("cache_miss_total", "Total cache misses")
    retrieve_latency_seconds = Histogram("retrieve_latency_seconds", "Retrieve latency")
    context_latency_seconds = Histogram("context_latency_seconds", "Context latency")
else:
    retrieve_requests_total = context_requests_total = None
    ingest_files_total = ingest_errors_total = None
    cache_hit_total = cache_miss_total = None
    retrieve_latency_seconds = context_latency_seconds = None


def metrics_text() -> bytes:
    if not Counter:
        return b"prometheus_client_not_installed 1\n"
    return generate_latest()

