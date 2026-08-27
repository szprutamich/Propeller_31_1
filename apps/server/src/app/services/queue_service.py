"""
Async Queue Contract (ADR-003, docs/LLM_Gateway_API_Contract_V1.0.md §6;
Implementation Guide §2.1.4).

POC substitution (ADR-004/gap-analysis.md §3): production target is RabbitMQ
priority queues with KEDA consumer auto-scaling; here an `asyncio.PriorityQueue`
per-process plays the same role, with the identical externally-visible contract:
`202 Queued` + `queue_id` + `status_url` + `retry_after_seconds`, lifecycle
states `queued -> processing -> completed|failed|expired -> dead_lettered`,
and `Idempotency-Key` de-duplication.
"""
import asyncio
import time
import uuid
from dataclasses import dataclass, field
from typing import Awaitable, Callable, Optional

from app.core.config import settings
from app.services.state_store import state_store

TIER_PRIORITY = {"enterprise": 0, "pro": 1, "basic": 2, "free": 3}

STATE_QUEUED = "queued"
STATE_PROCESSING = "processing"
STATE_COMPLETED = "completed"
STATE_FAILED = "failed"
STATE_EXPIRED = "expired"
STATE_DEAD_LETTERED = "dead_lettered"

_JOB_KEY_PREFIX = "queue:job:"
_IDEMPOTENCY_PREFIX = "idempotency:"

ProcessorFn = Callable[[dict], Awaitable[dict]]


@dataclass
class QueueJob:
    queue_id: str
    tier: str
    payload: dict
    enqueued_at: float
    expires_at: float
    status: str = STATE_QUEUED
    processing_started_at: Optional[float] = None
    completed_at: Optional[float] = None
    retry_count: int = 0
    result: Optional[dict] = None
    error: Optional[dict] = None
    dead_letter_reason: Optional[str] = None


class QueueManager:
    """Single process-wide priority queue + background consumers."""

    def __init__(self, num_consumers: int = 3):
        # NOTE: intentionally NOT constructed here. asyncio.Queue/PriorityQueue
        # lazily binds its internal wait primitives to whichever event loop is
        # running the first time it's awaited. Because this manager is a
        # process-wide singleton created at import time, but each app
        # lifecycle (e.g. every `with TestClient(app)` in the test suite, or a
        # real process restart) may run on a *different* event loop, binding
        # once at import time causes "Future attached to a different loop"
        # RuntimeErrors on the 2nd+ lifecycle. Those errors are raised
        # synchronously (no await/suspend point) inside `_consume_loop`'s
        # broad except-continue, which turns into a tight, non-yielding busy
        # spin that pegs the CPU and starves every other coroutine (including
        # in-flight HTTP requests) -- observed as the whole app "hanging".
        # Fix: (re)create the queue in `start()`, which always runs inside the
        # event loop that will actually drive this lifecycle.
        self._queue: "asyncio.PriorityQueue[tuple[int, float, str]] | None" = None
        self._processor: Optional[ProcessorFn] = None
        self._consumers: list[asyncio.Task] = []
        self._num_consumers = num_consumers
        self._started = False

    def set_processor(self, processor: ProcessorFn) -> None:
        self._processor = processor

    def start(self) -> None:
        if self._started:
            return
        self._started = True
        self._queue = asyncio.PriorityQueue()
        for _ in range(self._num_consumers):
            self._consumers.append(asyncio.create_task(self._consume_loop()))

    async def stop(self) -> None:
        for task in self._consumers:
            task.cancel()
        self._consumers.clear()
        self._started = False
        self._queue = None

    def _job_key(self, queue_id: str) -> str:
        return f"{_JOB_KEY_PREFIX}{queue_id}"

    def _get_queue(self) -> "asyncio.PriorityQueue[tuple[int, float, str]]":
        # Defensive fallback in case a caller enqueues before the FastAPI
        # startup event has run `start()` (e.g. a stray script/test) --
        # normal request traffic always goes through `start()` first.
        if self._queue is None:
            self._queue = asyncio.PriorityQueue()
        return self._queue

    def queue_depth(self, tier: str | None = None) -> int:
        jobs = [
            state_store.get(k) for k in state_store.keys(_JOB_KEY_PREFIX)
        ]
        jobs = [j for j in jobs if j and j.get("status") == STATE_QUEUED]
        if tier:
            jobs = [j for j in jobs if j.get("tier") == tier]
        return len(jobs)

    def enqueue(self, tier: str, payload: dict, idempotency_key: str | None = None) -> QueueJob:
        if idempotency_key:
            existing_queue_id = state_store.get(f"{_IDEMPOTENCY_PREFIX}{idempotency_key}")
            if existing_queue_id:
                existing = self.get_status(existing_queue_id)
                if existing:
                    return QueueJob(**{**existing, "payload": payload})

        queue_id = str(uuid.uuid4())
        now = time.time()
        job = QueueJob(
            queue_id=queue_id,
            tier=tier,
            payload=payload,
            enqueued_at=now,
            expires_at=now + settings.QUEUE_JOB_TTL_SECONDS,
        )
        self._save(job)
        priority = TIER_PRIORITY.get(tier, 3)
        self._get_queue().put_nowait((priority, now, queue_id))

        if idempotency_key:
            state_store.set(
                f"{_IDEMPOTENCY_PREFIX}{idempotency_key}", queue_id,
                ttl_seconds=settings.IDEMPOTENCY_KEY_TTL_SECONDS,
            )
        return job

    def _save(self, job: QueueJob) -> None:
        ttl = None
        if job.status in (STATE_COMPLETED, STATE_FAILED, STATE_EXPIRED):
            ttl = settings.QUEUE_STATUS_RETENTION_SECONDS
        elif job.status == STATE_DEAD_LETTERED:
            ttl = 7 * 24 * 60 * 60
        state_store.set(self._job_key(job.queue_id), job.__dict__, ttl_seconds=ttl)

    def get_status(self, queue_id: str) -> dict | None:
        return state_store.get(self._job_key(queue_id))

    def list_dead_letters(self, tier: str | None = None) -> list[dict]:
        jobs = [state_store.get(k) for k in state_store.keys(_JOB_KEY_PREFIX)]
        jobs = [j for j in jobs if j and j.get("status") == STATE_DEAD_LETTERED]
        if tier:
            jobs = [j for j in jobs if j.get("tier") == tier]
        return jobs

    def replay(self, queue_id: str) -> QueueJob | None:
        record = self.get_status(queue_id)
        if not record or record["status"] != STATE_DEAD_LETTERED:
            return None
        now = time.time()
        job = QueueJob(
            queue_id=queue_id,
            tier=record["tier"],
            payload=record["payload"],
            enqueued_at=now,
            expires_at=now + settings.QUEUE_JOB_TTL_SECONDS,
            retry_count=record.get("retry_count", 0),
        )
        self._save(job)
        priority = TIER_PRIORITY.get(job.tier, 3)
        self._get_queue().put_nowait((priority, now, queue_id))
        return job

    def discard(self, queue_id: str) -> bool:
        record = self.get_status(queue_id)
        if not record:
            return False
        state_store.delete(self._job_key(queue_id))
        return True

    async def _consume_loop(self) -> None:
        while True:
            try:
                _, _, queue_id = await self._get_queue().get()
                record = self.get_status(queue_id)
                if record is None:
                    continue

                if time.time() > record["expires_at"] and record["status"] == STATE_QUEUED:
                    record["status"] = STATE_EXPIRED
                    self._save(QueueJob(**{**record, "status": STATE_EXPIRED}))
                    record["status"] = STATE_DEAD_LETTERED
                    record["dead_letter_reason"] = "ttl_expired"
                    self._save(QueueJob(**record))
                    continue

                record["status"] = STATE_PROCESSING
                record["processing_started_at"] = time.time()
                self._save(QueueJob(**record))

                try:
                    if self._processor is None:
                        raise RuntimeError("No queue processor registered")
                    result = await self._processor(record["payload"])
                    record["status"] = STATE_COMPLETED
                    record["completed_at"] = time.time()
                    record["result"] = result
                    self._save(QueueJob(**record))
                except Exception as exc:  # noqa: BLE001
                    record["retry_count"] = record.get("retry_count", 0) + 1
                    if record["retry_count"] >= 3:
                        record["status"] = STATE_DEAD_LETTERED
                        record["dead_letter_reason"] = "max_retries_exceeded"
                        record["error"] = {"code": "max_retries_exceeded", "message": str(exc)}
                        self._save(QueueJob(**record))
                    else:
                        record["status"] = STATE_QUEUED
                        self._save(QueueJob(**record))
                        priority = TIER_PRIORITY.get(record["tier"], 3)
                        self._get_queue().put_nowait((priority, time.time(), queue_id))
            except asyncio.CancelledError:
                break
            except Exception:  # noqa: BLE001
                # Defense-in-depth: never let an unexpected error turn this
                # into a non-yielding busy-spin that starves the event loop
                # (this is what happened before `_get_queue()` fixed the
                # cross-event-loop binding bug -- kept as a safety net).
                await asyncio.sleep(0.05)
                continue


queue_manager = QueueManager()
