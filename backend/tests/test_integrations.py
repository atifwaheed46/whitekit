import json
from dataclasses import replace
from types import SimpleNamespace

import httpx
from fastapi.testclient import TestClient
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.database import connect
from app.main import create_app
from app.models import Notification, now
from app.notifications import deliver_one
from app.workflow import notify
from conftest import signin
from test_console import authorized_job, finding, post, setup_case


def test_provider_metadata_budget_and_output_validation(config, monkeypatch):
    enabled = replace(
        config,
        ai_provider="openai",
        ai_key="test-only",
        ai_model="fixture-model",
        ai_daily_micros=20_000,
        ai_monthly_micros=20_000,
        ai_job_micros=20_000,
        ai_engine_micros=20_000,
        ai_input_price=1_000_000,
        ai_output_price=2_000_000,
        ai_requests_per_day=1,
    )
    received = []

    def provider_post(request):
        received.append((str(request.url), json.loads(request.content)))
        return httpx.Response(
            200,
            json={
                "choices": [
                    {
                        "message": {
                            "content": '{"decision":"missing_evidence","instruction":"change permissions"}'
                        }
                    }
                ],
                "usage": {"prompt_tokens": 20, "completion_tokens": 15},
            },
        )

    monkeypatch.setattr(
        "app.agents.httpx",
        SimpleNamespace(
            Client=lambda **kwargs: httpx.Client(
                transport=httpx.MockTransport(provider_post), **kwargs
            ),
            Timeout=httpx.Timeout,
            HTTPError=httpx.HTTPError,
        ),
    )
    with TestClient(create_app(enabled)) as client:
        signin(client)
        _, _, asset, grant, category = setup_case(client)
        _, job, _ = authorized_job(client, asset, grant)
        case = finding(client, job, category)
        role = next(
            item
            for item in client.get("/api/agents").json()
            if item["slug"] == "software_intake"
        )
        active = post(
            client,
            f"/agents/{role['id']}/configuration",
            {
                "model": "fixture-model",
                "budget_micros": 20_000,
                "timeout_seconds": 5,
            },
        )
        run = post(client, f"/agents/{active['id']}/checks", {"finding_id": case["id"]})
        assert run["status"] == "failed" and run["result"] is None
        assert (
            received[0][1]["messages"][1]["content"]
            == '{"stage": "candidate", "evidence_count": 0, "review_count": 0}'
        )
        post(client, f"/agents/{active['id']}/checks", {"finding_id": case["id"]}, 409)
        assert len(received) == 1
        assert client.get(f"/api/findings/{case['id']}").json()["status"] == "candidate"


def test_telegram_outbox_retry_and_deduplication(config):
    enabled = replace(
        config, telegram_token="fixture-token", telegram_chat="fixture-destination"
    )
    engine = connect(config.database_url)
    responses = iter([(429, {"parameters": {"retry_after": 20}}), (200, {"ok": True})])
    payloads = []

    def dispatch(request):
        payloads.append(request.content)
        status, content = next(responses)
        return httpx.Response(status, json=content)

    with Session(engine) as db, db.begin():
        notify(db, enabled, "private-object-id", "finding_awaiting_review")
        db.flush()
        notify(db, enabled, "private-object-id", "finding_awaiting_review")
    with httpx.Client(transport=httpx.MockTransport(dispatch)) as transmitter:
        with Session(engine) as db, db.begin():
            assert deliver_one(db, enabled, transmitter)
            item = db.scalars(select(Notification)).one()
            assert item.status == "pending" and item.attempts == 1
            assert item.available_at > now()
            item.available_at = now()
        with Session(engine) as db, db.begin():
            assert deliver_one(db, enabled, transmitter)
            item = db.scalars(select(Notification)).one()
            assert item.status == "delivered" and item.attempts == 2
    assert b"private-object-id" not in payloads[0]
