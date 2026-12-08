"""JobRunner: ejecuta tareas en segundo plano (procesos spawn o hilos según JOB_EXECUTOR)."""
from __future__ import annotations

import multiprocessing
import threading
from concurrent.futures import Future, ProcessPoolExecutor, ThreadPoolExecutor


class JobRunner:
    def __init__(self) -> None:
        self.executor_kind = "thread"
        self.workers = 2
        self.db_url = ""
        self.projects_dir = ""
        self._pool = None
        self._lock = threading.Lock()
        self._futures: dict[int, Future] = {}

    def configure(self, executor: str, workers: int, db_url: str, projects_dir: str) -> None:
        self.executor_kind = "thread" if executor == "thread" else "process"
        self.workers = max(1, int(workers))
        self.db_url = db_url
        self.projects_dir = projects_dir

    def _get_pool(self):
        with self._lock:
            if self._pool is None:
                if self.executor_kind == "thread":
                    self._pool = ThreadPoolExecutor(max_workers=self.workers)
                else:
                    ctx = multiprocessing.get_context("spawn")
                    self._pool = ProcessPoolExecutor(max_workers=self.workers, mp_context=ctx)
            return self._pool

    def submit(self, fn, job_id: int, ctx: dict) -> Future:
        """Envía fn(job_id, ctx). ctx solo contiene tipos simples."""
        fut = self._get_pool().submit(fn, job_id, ctx)
        self._futures[job_id] = fut
        return fut

    def future_for(self, job_id: int) -> Future | None:
        return self._futures.get(job_id)

    def mark_orphans(self) -> int:
        """Marca como error los trabajos que quedaron pending/running tras un reinicio."""
        if not self.db_url:
            return 0
        from .store import JobStore

        return JobStore.for_url(self.db_url).mark_orphans()


job_runner = JobRunner()
