# api/app/routes.py
import uuid
import logging
from typing import List, Optional
from fastapi import APIRouter, Depends, HTTPException, Request, Header, Response, status
from pydantic import BaseModel, Field
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy import select
from sqlalchemy.orm import selectinload

from .db import get_db_session
from . import models
from .auth import get_current_user, authenticate_and_get_token, set_access_cookie, create_access_token
from .queue_client import QueueClient
from .config import settings
from .metrics import api_job_enqueued_counter, api_job_enqueue_latency_seconds

logger = logging.getLogger(__name__)
router = APIRouter()

# Pydantic schemas (lightweight here — we have a schemas.py file too; duplication is minimal and intentional)
class LoginRequest(BaseModel):
    username: str
    password: str

class StepSpec(BaseModel):
    id: str
    type: str
    model: Optional[str] = None
    params: dict = Field(default_factory=dict)

class WorkflowRequest(BaseModel):
    name: str
    steps: List[StepSpec]
    input: dict

class JobStatusStep(BaseModel):
    id: str
    status: str
    output: Optional[dict] = None
    model: Optional[str] = None

class JobStatusResponse(BaseModel):
    job_id: str
    status: str
    steps: List[JobStatusStep]
    created_at: Optional[str] = None
    updated_at: Optional[str] = None

# Single QueueClient instance (per-app pattern)
_queue_client: Optional[QueueClient] = None

def get_queue_client() -> QueueClient:
    global _queue_client
    if _queue_client is None:
        _queue_client = QueueClient()
    return _queue_client

# --- Auth routes ---
@router.post("/auth/login", status_code=status.HTTP_200_OK)
async def login(payload: LoginRequest, response: Response, db: AsyncSession = Depends(get_db_session)):
    """
    Authenticate user and return JWT in JSON and set HttpOnly cookie for browser clients.
    401 on bad credentials.
    """
    token = await authenticate_and_get_token(payload.username, payload.password, db)
    # set cookie for browsers
    set_access_cookie(response, token)
    logger.info("User logged in", extra={"user": payload.username})
    return {"access_token": token, "token_type": "bearer"}

# --- Workflow submission ---
@router.post("/workflows", status_code=status.HTTP_202_ACCEPTED)
async def submit_workflow(
    workflow: WorkflowRequest,
    request: Request,
    response: Response,
    idempotency_key: Optional[str] = Header(None, alias="Idempotency-Key"),
    user = Depends(get_current_user),
    db: AsyncSession = Depends(get_db_session),
):
    """
    Enqueue a workflow for async processing.
    - Validates payload via pydantic.
    - Uses Redis-backed queue client for enqueue with idempotency.
    - Inserts job + steps into DB transactionally before enqueue to ensure persistence.
    - Returns 202 Accepted with job_id, or 409/429/503 on conflicts/backpressure.
    """
    job_id = str(uuid.uuid4())
    qclient = get_queue_client()

    # Create DB Job + Steps in transaction: ensures persistent metadata exists prior to enqueue
    try:
        new_job = models.Job(
            job_id=job_id,
            user_id=user.id if hasattr(user, "id") else None,
            name=workflow.name,
            status="queued",
            input=workflow.input,
            result=None,
            meta={"submitted_by": getattr(user, "username", None)}
        )
        db.add(new_job)
        # add steps
        for idx, s in enumerate(workflow.steps):
            step = models.Step(
                step_id=s.id,
                job_id=job_id,
                step_index=idx,
                step_type=s.type,
                model=s.model,
                status="queued",
                output=None
            )
            db.add(step)
        await db.flush()  # ensure rows exist before enqueue
    except Exception as exc:
        logger.exception("DB error creating job: %s", exc, extra={"job_id": job_id})
        raise HTTPException(status_code=status.HTTP_500_INTERNAL_SERVER_ERROR, detail="db_error")

    # Enqueue with idempotency handling and metrics
    import time
    start = time.time()
    enqueued, existing = await qclient.enqueue(job_id=job_id, payload={"name": workflow.name, "steps": [s.dict() for s in workflow.steps], "input": workflow.input}, idempotency_key=idempotency_key)
    elapsed = time.time() - start
    api_job_enqueue_latency_seconds.observe(elapsed)
    if not enqueued:
        if existing:
            # duplicate detected via idempotency key
            logger.info("Idempotent duplicate submission", extra={"job_id": existing, "idempotency_key": idempotency_key})
            raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail="duplicate_submission")
        else:
            # backpressure or enqueue failed
            logger.warning("Enqueue rejected or failed", extra={"job_id": job_id})
            raise HTTPException(status_code=status.HTTP_503_SERVICE_UNAVAILABLE, detail="enqueue_failed_or_backpressure")

    api_job_enqueued_counter.inc()
    logger.info("Workflow enqueued", extra={"job_id": job_id, "user": getattr(user, "username", None)})
    return {"job_id": job_id, "status": "queued"}

# --- Job status and result endpoints ---
@router.get("/jobs/{job_id}/status", response_model=JobStatusResponse)
async def job_status(job_id: str, user = Depends(get_current_user), db: AsyncSession = Depends(get_db_session)):
    """
    Return job status and per-step statuses.
    404 if job not found, 403 if job is not owned by user (simple multi-tenant check).
    """
    # Eager-load steps to avoid async lazy-load outside session (prevents MissingGreenlet)
    stmt = select(models.Job).options(selectinload(models.Job.steps)).where(models.Job.job_id == job_id)
    res = await db.execute(stmt)
    job = res.scalars().first()
    if not job:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="job_not_found")
    # simple ownership check
    if job.user_id and getattr(user, "id", None) != job.user_id:
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="forbidden")
    
    steps_serial = []
    for s in job.steps:
        steps_serial.append(JobStatusStep(id=s.step_id, status=s.status, output=s.output, model=s.model))
    return JobStatusResponse(job_id=job.job_id, status=job.status, steps=steps_serial, created_at=str(job.created_at), updated_at=str(job.updated_at))

@router.get("/jobs/{job_id}/result")
async def job_result(job_id: str, user = Depends(get_current_user), db: AsyncSession = Depends(get_db_session)):
    stmt = select(models.Job).where(models.Job.job_id == job_id)
    res = await db.execute(stmt)
    job = res.scalars().first()
    if not job:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="job_not_found")
    if job.user_id and getattr(user, "id", None) != job.user_id:
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="forbidden")
    if job.status != "completed":
        return {"job_id": job.job_id, "status": job.status, "result": None}
    return {"job_id": job.job_id, "status": job.status, "result": job.result}




