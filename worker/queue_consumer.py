# worker/queue_consumer.py
import asyncio
import json
import logging
import time
from datetime import datetime
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy import select, update
from .model_adapter import run_model_step
from .retry_policy import compute_retry_delay
from .metrics import (
    worker_jobs_processed_total,
    worker_job_processing_seconds,
    queue_length_gauge,
    dead_letter_queue_length_gauge,
)
from .graceful_shutdown import stop_signal
from . import retry_policy
from . import model_adapter
from api.app.queue_client import QueueClient
from api.app.db import get_session_maker
from api.app import models
from api.app.config import settings

logger = logging.getLogger(__name__)

class QueueConsumer:
    """
    Worker-side orchestrator:
    - Claims next workflow job step from Redis.
    - Executes step via model_adapter.
    - Updates DB statuses safely (with retry).
    - Applies retry policy and DLQ.
    - Reports Prometheus metrics.
    """

    def __init__(self):
        self.queue_client = QueueClient()
        self.session_maker = get_session_maker()
        self.poll_interval = settings.WORKER_POLL_INTERVAL_SEC
        self.step_timeout = settings.STEP_EXECUTION_TIMEOUT_SEC
        self.max_retries = settings.STEP_MAX_RETRIES

    async def _update_metrics(self):
        # update queue gauges
        qlen = await self.queue_client.length()
        if qlen is not None:
            queue_length_gauge.set(qlen)

        # DLQ length
        try:
            dlq_len = await self.queue_client._redis.llen(self.queue_client.dlq)
            dead_letter_queue_length_gauge.set(dlq_len)
        except Exception:
            pass

    async def process_one(self):
        """
        Attempts to claim and process a single job-step.
        Returns True if something was processed, False if queue empty.
        """
        await self._update_metrics()

        # Atomically claim next task from Redis
        item = await self.queue_client.claim_next(timeout=5)
        if not item:
            return False

        job_id = item.get("job_id")
        payload = item.get("payload", {})

        # start metrics timer
        start_time = time.time()

        # parse job and steps
        wf_name = payload.get("name")
        steps = payload.get("steps", [])
        input_data = payload.get("input", {})

        # We handle steps sequentially (simplified)
        try:
            async with self.session_maker() as session:
                for step_spec in steps:
                    # load step from DB
                    step_id = step_spec["id"]
                    stmt = select(models.Step).where(models.Step.step_id == step_id)
                    res = await session.execute(stmt)
                    step = res.scalars().first()

                    if not step:
                        logger.error("Step missing in DB", extra={"step_id": step_id})
                        continue

                    if step.status == "completed":
                        logger.info("Skipping completed step", extra={"step_id": step_id})
                        continue

                    
                    await session.execute(
                        update(models.Step)
                        .where(models.Step.step_id == step_id)
                        .values(status="running", started_at=datetime.utcnow())
                    )
                    await session.commit()

                    # run model step with timeout
                    try:
                        output = await asyncio.wait_for(
                            run_model_step(step_spec, input_data),
                            timeout=self.step_timeout
                        )

                        # update DB with success 
                        await session.execute(
                            update(models.Step)
                            .where(models.Step.step_id == step_id)
                            .values(
                                status="completed",
                                finished_at=datetime.utcnow(),
                                output=output,
                            )
                        )
                        await session.commit()

                        # update input for next step
                        input_data = output

                    except asyncio.TimeoutError:
                        logger.warning("Step timeout", extra={"step_id": step_id, "job_id": job_id})
                        await self._handle_step_retry(session, step)
                    except Exception as exc:
                        logger.exception("Step failed", extra={"step_id": step_id, "job_id": job_id})
                        await self._handle_step_retry(session, step)

                # update job final status
                stmt = select(models.Step).where(models.Step.job_id == job_id)
                res = await session.execute(stmt)
                all_steps = res.scalars().all()
                if all(s.status == "completed" for s in all_steps):
                    await session.execute(
                        update(models.Job)
                        .where(models.Job.job_id == job_id)
                        .values(status="completed", result=input_data)
                    )
                elif any(s.status == "failed" for s in all_steps):
                    await session.execute(
                        update(models.Job)
                        .where(models.Job.job_id == job_id)
                        .values(status="failed")
                    )
                else:
                    # some still queued/running
                    await session.execute(
                        update(models.Job)
                        .where(models.Job.job_id == job_id)
                        .values(status="running")
                    )
                await session.commit()

        finally:
            # ack processed
            await self.queue_client.ack_processed(item)
            elapsed = time.time() - start_time
            worker_jobs_processed_total.inc()
            worker_job_processing_seconds.observe(elapsed)

        return True

    async def _handle_step_retry(self, session: AsyncSession, step: models.Step):
        """Retries a failed step or sends to DLQ."""
        step.retry_count += 1
        if step.retry_count > self.max_retries:
            # mark failed permanently — FIXED finished_at=datetime.utcnow()
            await session.execute(
                update(models.Step)
                .where(models.Step.step_id == step.step_id)
                .values(status="failed", finished_at=datetime.utcnow())
            )
            await session.commit()
            logger.error("Step moved to failed permanently", extra={"step_id": step.step_id})
        else:
            # exponential backoff
            delay = compute_retry_delay(step.retry_count)
            logger.warning("Retrying step", extra={"step_id": step.step_id, "retry_count": step.retry_count})
            await asyncio.sleep(delay)
            await session.execute(
                update(models.Step)
                .where(models.Step.step_id == step.step_id)
                .values(status="queued")
            )
            await session.commit()

    async def run_forever(self):
        """Main worker loop with graceful shutdown."""
        logger.info("Worker started")
        while not stop_signal.is_set():
            processed = await self.process_one()
            if not processed:
                await asyncio.sleep(self.poll_interval)
        logger.info("Worker stopped")
