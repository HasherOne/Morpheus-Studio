from __future__ import annotations

import asyncio
import time
import traceback
import uuid
from dataclasses import asdict, dataclass, field
from typing import Any, Awaitable, Callable

from .events import bus


@dataclass
class Job:
    id: str
    kind: str
    status: str = "queued"  # queued | running | done | error
    progress: float = 0.0
    message: str = ""
    result: Any = None
    error: str | None = None
    created: float = field(default_factory=time.time)
    finished: float | None = None

    def public(self) -> dict[str, Any]:
        return asdict(self)


class JobManager:
    def __init__(self) -> None:
        self.jobs: dict[str, Job] = {}

    def _publish(self, job: Job) -> None:
        bus.publish({"type": "job", "job": job.public()})

    def update(self, job: Job, progress: float | None = None, message: str | None = None) -> None:
        if progress is not None:
            job.progress = max(0.0, min(1.0, progress))
        if message is not None:
            job.message = message
        self._publish(job)

    def submit(self, kind: str, runner: Callable[[Job], Awaitable[Any]]) -> Job:
        job = Job(id=uuid.uuid4().hex[:12], kind=kind)
        self.jobs[job.id] = job
        self._publish(job)

        async def _run() -> None:
            job.status = "running"
            self._publish(job)
            try:
                job.result = await runner(job)
                job.status = "done"
                job.progress = 1.0
            except Exception as exc:  # surfaced to the UI
                job.status = "error"
                job.error = f"{type(exc).__name__}: {exc}"
                traceback.print_exc()
            job.finished = time.time()
            self._publish(job)

        asyncio.create_task(_run())
        return job


jobs = JobManager()
