"""Bounded local background job runner for TerraShield 2.0 analyses."""

from __future__ import annotations

from collections.abc import Callable
from concurrent.futures import Future, ThreadPoolExecutor
from threading import Lock
from typing import Any


class BoundedJobRunner:
    """Executes bounded geospatial jobs in a fixed-size worker pool.

    Designed as a clean local P0 adapter replaceable by a Redis/Celery worker in P1.
    """

    def __init__(self, max_workers: int = 2) -> None:
        self.max_workers = max(1, int(max_workers))
        self._executor = ThreadPoolExecutor(
            max_workers=self.max_workers,
            thread_name_prefix="terrashield-job",
        )
        self._lock = Lock()
        self._futures: dict[str, Future[Any]] = {}

    def submit(
        self, job_id: str, fn: Callable[..., Any], kwargs: dict[str, Any]
    ) -> Future[Any]:
        with self._lock:
            fut = self._executor.submit(fn, **kwargs)
            self._futures[job_id] = fut

            def _cleanup(_: Future[Any]) -> None:
                with self._lock:
                    self._futures.pop(job_id, None)

            fut.add_done_callback(_cleanup)
            return fut

    def active_count(self) -> int:
        with self._lock:
            return sum(1 for f in self._futures.values() if not f.done())

    def shutdown(self, wait: bool = True) -> None:
        self._executor.shutdown(wait=wait)
