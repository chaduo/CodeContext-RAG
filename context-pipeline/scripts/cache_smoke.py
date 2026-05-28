from __future__ import annotations

import argparse
import os
import sys
import time
from pathlib import Path


ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from app.cache.redis_cache import cache_get_or_compute, cache_status, clear_cache
from app.retrieval.context_builder import build_context


def main() -> None:
    parser = argparse.ArgumentParser(description="Smoke test optional Redis cache.")
    parser.add_argument("--redis-url", default=os.getenv("REDIS_URL", ""))
    parser.add_argument("--clear", action="store_true", help="Clear context-pipeline cache keys first.")
    parser.add_argument("--context", action="store_true", help="Run a real build_context cache check.")
    args = parser.parse_args()

    if args.redis_url:
        os.environ["REDIS_URL"] = args.redis_url
    if args.clear:
        print({"cleared": clear_cache()})

    print({"status": cache_status()})

    first_started = time.perf_counter()
    first_value, first_hit = cache_get_or_compute(
        "smoke",
        {"query": "empty title sentiment fallback"},
        lambda: {"computed": True, "time": time.time()},
        ttl_seconds=60,
    )
    first_ms = round((time.perf_counter() - first_started) * 1000, 2)

    second_started = time.perf_counter()
    second_value, second_hit = cache_get_or_compute(
        "smoke",
        {"query": "empty title sentiment fallback"},
        lambda: {"computed": False, "time": time.time()},
        ttl_seconds=60,
    )
    second_ms = round((time.perf_counter() - second_started) * 1000, 2)

    print(
        {
            "simple_cache": {
                "first_hit": first_hit,
                "second_hit": second_hit,
                "same_value": first_value == second_value,
                "first_ms": first_ms,
                "second_ms": second_ms,
            }
        }
    )

    if args.context:
        payload = {
            "task": "fix empty title sentiment fallback",
            "budget_tokens": 1000,
            "use_ragflow": True,
            "use_codegraph": True,
        }
        first_started = time.perf_counter()
        first_context = build_context(payload)
        first_ms = round((time.perf_counter() - first_started) * 1000, 2)
        second_started = time.perf_counter()
        second_context = build_context(payload)
        second_ms = round((time.perf_counter() - second_started) * 1000, 2)
        print(
            {
                "context_cache": {
                    "first_hit": first_context.get("cache", {}).get("hit"),
                    "second_hit": second_context.get("cache", {}).get("hit"),
                    "first_ms": first_ms,
                    "second_ms": second_ms,
                    "retrieval_backends": second_context.get("retrieval_backends", []),
                }
            }
        )


if __name__ == "__main__":
    main()

