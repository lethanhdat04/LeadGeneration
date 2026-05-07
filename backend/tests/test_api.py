"""FastAPI endpoint tests.

We don't spin up uvicorn — we use FastAPI's TestClient against the in-app
ASGI surface. The DB dependency is overridden so repository calls hit the
in-memory store from conftest, and the lifespan is replaced with a no-op
so we don't try to connect to a real Postgres.
"""

from __future__ import annotations

from collections.abc import AsyncIterator
from contextlib import asynccontextmanager

import pytest
from fastapi.testclient import TestClient

from src.config import get_settings
from src.db.client import get_db
from src.main import app
from src.workers.pipeline import run_campaign_sync


@asynccontextmanager
async def _noop_lifespan(_app) -> AsyncIterator[None]:
    yield


@pytest.fixture
def client(patched_repo, fake_db, monkeypatch: pytest.MonkeyPatch) -> TestClient:
    get_settings.cache_clear()
    app.dependency_overrides[get_db] = lambda: fake_db
    # Skip lifespan startup (DB connect/migrate) — we don't have real Postgres.
    monkeypatch.setattr(app.router, "lifespan_context", _noop_lifespan)
    with TestClient(app, raise_server_exceptions=True) as c:
        yield c
    app.dependency_overrides.clear()


def test_root(client: TestClient) -> None:
    res = client.get("/")
    assert res.status_code == 200
    body = res.json()
    assert body["name"] == "lead-pipeline"
    assert body["demo_mode"] is True


def test_healthz(client: TestClient) -> None:
    assert client.get("/healthz").status_code == 200


def test_create_campaign_returns_pending(
    client: TestClient, patched_repo, fake_db
) -> None:
    payload = {
        "name": "Q1 SaaS",
        "target_roles": ["CTO"],
        "company_size": "10-50",
        "industries": ["SaaS"],
        "geography": ["US"],
        "signals": ["Series A"],
        "lead_count": 5,
    }
    res = client.post("/api/campaigns", json=payload)
    assert res.status_code == 202
    body = res.json()
    assert body["name"] == "Q1 SaaS"
    assert body["status"] == "pending"
    # Running campaign was created in store.
    assert len(patched_repo.campaigns) == 1


async def test_list_and_get_lead(
    client: TestClient, patched_repo, fake_db
) -> None:
    from src.models.campaign import ICPDefinition

    icp = ICPDefinition(
        target_roles=["CTO"], company_size="10-50", industries=["SaaS"]
    )
    await run_campaign_sync(fake_db, name="api-test", icp=icp, lead_count=3)

    # List
    res = client.get("/api/leads")
    assert res.status_code == 200
    leads = res.json()
    assert len(leads) == 3

    # Get one
    lead_id = leads[0]["id"]
    res = client.get(f"/api/leads/{lead_id}")
    assert res.status_code == 200
    assert res.json()["id"] == lead_id


async def test_filters_by_min_score(
    client: TestClient, patched_repo, fake_db
) -> None:
    from src.models.campaign import ICPDefinition

    icp = ICPDefinition(
        target_roles=["CTO"], company_size="10-50", industries=["SaaS"]
    )
    await run_campaign_sync(fake_db, name="filter-test", icp=icp, lead_count=10)

    res = client.get("/api/leads?min_score=8")
    assert res.status_code == 200
    leads = res.json()
    assert all(lead["score"] >= 8 for lead in leads)


async def test_approve_and_sent_transitions(
    client: TestClient, patched_repo, fake_db
) -> None:
    from src.models.campaign import ICPDefinition

    icp = ICPDefinition(
        target_roles=["CTO"], company_size="10-50", industries=["SaaS"]
    )
    await run_campaign_sync(fake_db, name="approve-test", icp=icp, lead_count=3)
    leads = client.get("/api/leads").json()
    lead_id = leads[0]["id"]

    approved = client.post(f"/api/leads/{lead_id}/approve").json()
    assert approved["status"] == "approved"
    sent = client.post(f"/api/leads/{lead_id}/sent").json()
    assert sent["status"] == "sent"


async def test_csv_export(client: TestClient, patched_repo, fake_db) -> None:
    from src.models.campaign import ICPDefinition

    icp = ICPDefinition(
        target_roles=["CTO"], company_size="10-50", industries=["SaaS"]
    )
    await run_campaign_sync(fake_db, name="csv-test", icp=icp, lead_count=3)

    res = client.get("/api/leads.csv")
    assert res.status_code == 200
    assert res.headers["content-type"].startswith("text/csv")
    body = res.text
    lines = body.strip().split("\n")
    assert lines[0].startswith("id,full_name,")
    assert len(lines) == 4  # header + 3 rows


async def test_usage_summary(client: TestClient, patched_repo, fake_db) -> None:
    res = client.get("/api/usage")
    assert res.status_code == 200
    body = res.json()
    assert "total_events" in body
    assert "by_stage" in body
