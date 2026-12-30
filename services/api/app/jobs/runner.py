"""Bounded local background job runner with cooperative cancellation for TerraShield 2.0."""

from __future__ import annotations

from collections.abc import Callable
from concurrent.futures import Future, ThreadPoolExecutor
from threading import Event, Lock
from typing import Any


class BoundedJobRunner:
    """Executes bounded geospatial jobs in a fixed-size worker pool.

    Supports cooperative cancellation flags checked between pipeline stages.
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
        self._cancel_events: dict[str, Event] = {}

    def submit(
        self, job_id: str, fn: Callable[..., Any], kwargs: dict[str, Any]
    ) -> Future[Any]:
        cancel_ev = Event()
        run_kwargs = dict(kwargs)
        run_kwargs.setdefault("cancel_event", cancel_ev)
        with self._lock:
            fut = self._executor.submit(fn, **run_kwargs)
            self._futures[job_id] = fut
            self._cancel_events[job_id] = cancel_ev

        def _cleanup(_: Future[Any]) -> None:
            with self._lock:
                self._futures.pop(job_id, None)
                self._cancel_events.pop(job_id, None)

        # A completed future invokes the callback immediately in this thread.
        fut.add_done_callback(_cleanup)
        return fut

    def request_cancel(self, job_id: str) -> bool:
        """Signal cooperative cancellation for a queued/running job; returns True if active."""
        with self._lock:
            ev = self._cancel_events.get(job_id)
            fut = self._futures.get(job_id)
            if ev is None:
                return False
            ev.set()
        if fut is not None:
            fut.cancel()  # Cancellation can invoke the cleanup callback immediately.
        return True

    def active_count(self) -> int:
        with self._lock:
            return sum(1 for f in self._futures.values() if not f.done())

    def shutdown(self, wait: bool = True) -> None:
        with self._lock:
            for ev in self._cancel_events.values():
                ev.set()
        self._executor.shutdown(wait=wait)
