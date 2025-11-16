# api/app/queue_client.py
import json
import logging
from typing import Optional, Tuple
import asyncio
import redis.asyncio as aioredis
from .config import settings

logger = logging.getLogger(__name__)

class QueueClient:
    """
    Redis-backed reliable queue client for workflows.
    - Enqueue job payloads (JSON).
    - Use BRPOPLPUSH pattern for reliable pop and processing list.
    - Support DLQ push, queue length checks, idempotency key (simple Redis SETNX).
    """

    def __init__(self):
        # decode_responses False because we work with bytes/JSON; decode manually
        self._redis = aioredis.from_url(settings.REDIS_URL, decode_responses=False)
        self.queue = settings.REDIS_QUEUE_NAME
        self.processing_list = f"{self.queue}:processing"
        self.dlq = settings.REDIS_DLQ_NAME
        # idempotency TTL (seconds)
        self.idempotency_ttl = 60 * 60 * 24  # 24 hours

    async def ping(self) -> bool:
        try:
            pong = await self._redis.ping()
            return bool(pong)
        except Exception as exc:
            logger.warning("Redis ping failed: %s", exc)
            return False

    async def enqueue(self, job_id: str, payload: dict, idempotency_key: Optional[str] = None) -> Tuple[bool, Optional[str]]:
        """
        Enqueue a job payload. If idempotency_key provided, attempt SETNX on it.
        Returns (enqueued, existing_job_id_if_duplicate).
        """
        if idempotency_key:
            key = f"idemp:{idempotency_key}"
            try:
                set_ok = await self._redis.setnx(key, job_id)
                if not set_ok:
                    existing = await self._redis.get(key)
                    if existing:
                        try:
                            existing_decoded = existing.decode() if isinstance(existing, (bytes, bytearray)) else existing
                        except Exception:
                            existing_decoded = None
                        logger.info("Idempotent enqueue detected: key=%s existing=%s", key, existing_decoded)
                        return False, existing_decoded
                # set TTL
                await self._redis.expire(key, self.idempotency_ttl)
            except Exception as exc:
                logger.exception("Error setting idempotency key: %s", exc)
                # fall through to enqueue (best-effort)
        # Backpressure check (if queue too long, reject with no enqueue)
        qlen = await self.length()
        #  default backpressure threshold 100
        if qlen and qlen > 100:
            logger.warning("Backpressure: queue length %s exceeds threshold", qlen)
            return False, None

        try:
            payload_bytes = json.dumps({"job_id": job_id, "payload": payload}).encode("utf-8")
            # push to left so workers can BRPOPLPUSH from right
            await self._redis.lpush(self.queue, payload_bytes)
            logger.info("Enqueued job_id=%s to queue=%s (qlen=%s)", job_id, self.queue, qlen + 1 if qlen is not None else "unknown")
            return True, None
        except Exception as exc:
            logger.exception("Failed to enqueue job %s: %s", job_id, exc)
            return False, None

    async def length(self) -> Optional[int]:
        try:
            return await self._redis.llen(self.queue)
        except Exception as exc:
            logger.warning("Failed to get queue length: %s", exc)
            return None

    async def claim_next(self, timeout: int = 5) -> Optional[dict]:
        """
        Atomically pop from queue and push to processing list using BRPOPLPUSH.
        Returns the decoded payload dict or None if timeout.
        """
        try:
            # BRPOPLPUSH pops from right of queue and pushes to left of processing_list
            raw = await self._redis.brpoplpush(self.queue, self.processing_list, timeout=timeout)
            if not raw:
                return None
            # raw is bytes; decode and parse JSON
            if isinstance(raw, (bytes, bytearray)):
                raw = raw.decode("utf-8")
            obj = json.loads(raw)
            logger.debug("Claimed payload for processing: job_id=%s", obj.get("job_id"))
            return obj
        except Exception as exc:
            logger.exception("Error claiming next item from queue: %s", exc)
            return None

    async def ack_processed(self, processed_payload: dict) -> bool:
        """
        Remove processed payload from processing list (LREM).
        """
        try:
            raw = json.dumps(processed_payload).encode("utf-8")
            removed = await self._redis.lrem(self.processing_list, 0, raw)
            logger.debug("Ack processed payload job_id=%s removed=%s", processed_payload.get("job_id"), removed)
            return removed > 0
        except Exception as exc:
            logger.exception("Failed to ack processed payload: %s", exc)
            return False

    async def move_to_dlq(self, payload: dict, reason: Optional[str] = None) -> bool:
        try:
            record = {"payload": payload, "reason": reason}
            await self._redis.lpush(self.dlq, json.dumps(record).encode("utf-8"))
            logger.warning("Moved job to DLQ job_id=%s reason=%s", payload.get("job_id"), reason)
            return True
        except Exception as exc:
            logger.exception("Failed to move to DLQ: %s", exc)
            return False

    async def requeue_stuck(self, processing_timeout_sec: int = 60*5) -> int:
        """
        Scan processing_list and move items older than processing_timeout back to queue.
        NOTE: This requires items to have timestamp metadata in payload to be effective.
        Returns number of items requeued.
        """
        requeued = 0
        try:
            # naive implementation: iterate processing_list and attempt to requeue everything
            # In a production system, include timestamps and selective requeue based on age.
            items = await self._redis.lrange(self.processing_list, 0, -1)
            for raw in items:
                # move each back to main queue
                await self._redis.lrem(self.processing_list, 0, raw)
                await self._redis.rpush(self.queue, raw)
                requeued += 1
            if requeued:
                logger.info("Requeued %d stuck items from processing list", requeued)
        except Exception as exc:
            logger.exception("Failed to requeue stuck items: %s", exc)
        return requeued

    async def close(self):
        try:
            await self._redis.close()
        except Exception:
            pass
