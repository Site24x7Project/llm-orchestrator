# tests/integration/test_end_to_end.py
import pytest
import asyncio
import json
import os
import tempfile
from httpx import AsyncClient
from api.app.main import app
from api.app.config import settings
from api.app.db import init_db, get_engine
from sqlalchemy.ext.asyncio import create_async_engine
from sqlalchemy import select
from api.app import models

# This integration test patches QueueClient used by routes to avoid needing real Redis.
class FakeQueueClient:
    def __init__(self):
        self.enqueued = []

    async def enqueue(self, job_id: str, payload: dict, idempotency_key=None):
        self.enqueued.append((job_id, payload, idempotency_key))
        return True, None

@pytest.fixture(autouse=True)
def prepare_db(tmp_path, monkeypatch):
    # Use a temporary sqlite file for integration test DB
    db_file = tmp_path / "test_db.sqlite"
    db_url = f"sqlite+aiosqlite:///{db_file}"
    # patch settings
    monkeypatch.setattr(settings, "DATABASE_URL", db_url)
    # ensure DB initialized
    asyncio.get_event_loop().run_until_complete(init_db())
    yield
    # teardown: remove file (tmp_path is ephemeral)

@pytest.mark.asyncio
async def test_submit_workflow_and_status(monkeypatch):
    # patch get_queue_client to return fake
    from api.app import routes
    fake_q = FakeQueueClient()
    monkeypatch.setattr(routes, "get_queue_client", lambda: fake_q)

    async with AsyncClient(app=app, base_url="http://testserver") as client:
        # first, create demo user directly in DB (use models)
        # login flow expects demo user to exist; create minimal user row
        # Use the app's DB session maker to insert user
        from api.app.db import get_session_maker
        Session = get_session_maker()
        async with Session() as s:
            user = models.User(username="demo_integration", password_hash="demo")
            s.add(user)
            await s.commit()

        # Create JWT for that user
        from api.app.auth import create_access_token
        token = create_access_token("demo_integration")

        wf = {
            "name": "integration_test_wf",
            "steps": [
                {"id": "s1", "type": "summarize", "model": "local_mock", "params": {}}
            ],
            "input": {"text": "Integration test text"}
        }

        headers = {"Authorization": f"Bearer {token}"}
        r = await client.post("/workflows", json=wf, headers=headers)
        assert r.status_code in (200, 202)
        body = r.json()
        job_id = body.get("job_id")
        assert job_id

        # Poll status endpoint (note: because we patched queue_client, worker won't run here;
        # the API inserted DB rows. We expect a job row to exist and status 'queued' or 'running')
        r2 = await client.get(f"/jobs/{job_id}/status", headers=headers)
        assert r2.status_code == 200
        status_body = r2.json()
        assert status_body["job_id"] == job_id
        assert isinstance(status_body.get("steps"), list)
