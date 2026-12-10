from datetime import datetime, timedelta, timezone

import pytest
from fastapi.testclient import TestClient
from sqlalchemy.orm import Session

from app.database import connect
from app.main import create_app
from app.models import EvidenceBlob, Job, Rule, now
from conftest import signin


def post(client, path, data, expected=201):
    response = client.post(f"/api{path}", json=data)
    assert response.status_code == expected, response.text
    return response.json()


def setup_case(admin, *, web=False, verified=True, excluded=False):
    program = post(
        admin,
        "/programs",
        {"name": "Example rules", "url": "https://example.com/rules"},
    )
    ecosystem, category = (
        ("api", "IDOR") if web else ("wordpress_plugin", "Broken access control")
    )
    definition = {
        "version": "v1",
        "source_url": "https://example.com/rules",
        "verified": verified,
        "allowed_ecosystems": [ecosystem],
        "eligible_categories": [category],
        "limitations": "Imported evidence review",
        "reporting_requirements": "Include supported impact",
        "excluded_targets": ["example"] if excluded else [],
    }
    rules = post(admin, f"/programs/{program['id']}/rules", definition)
    target = {"origin": "https://example.com"} if web else {"identifier": "example"}
    asset = post(
        admin,
        f"/engines/{'web' if web else 'software'}/assets",
        {
            "program_id": program["id"],
            "name": "Example component",
            "ecosystem": ecosystem,
            "version": "1.0",
            **target,
        },
    )
    expires = (datetime.now(timezone.utc) + timedelta(days=2)).isoformat()
    grant = {
        "asset_id": asset["id"],
        "rule_id": rules["id"],
        "expires_at": expires,
        "basis": "Review approved by researcher",
    }
    return program, definition, asset, grant, category


def authorized_job(admin, asset, grant):
    approval = post(admin, "/authorizations", grant)
    request = {
        "asset_id": asset["id"],
        "authorization_id": approval["id"],
        "title": "Review job",
        "idempotency_key": "job-1",
    }
    job = post(admin, "/jobs", request)
    assert post(admin, "/jobs", request)["id"] == job["id"]
    post(admin, f"/jobs/{job['id']}/actions", {"action": "start"}, 200)
    return approval, job, request


def finding(admin, job, category):
    return post(
        admin,
        "/findings",
        {
            "job_id": job["id"],
            "title": "Imported case",
            "category": category,
            "summary": "<script>evidence summary</script>",
        },
    )


def decision(client, case, state, value, *, expected=200, evidence_id=None, **extra):
    payload = {
        "expected_status": state,
        "decision": value,
        "rationale": "Review observations recorded by researcher",
        **extra,
    }
    if evidence_id:
        payload["evidence_ids"] = [evidence_id]
    return post(client, f"/findings/{case['id']}/reviews", payload, expected)


def test_full_disclosure_lifecycle(config, clients):
    admin, reviewer = clients
    _, _, asset, grant, category = setup_case(admin)
    _, job, _ = authorized_job(admin, asset, grant)
    case = finding(admin, job, category)
    path = f"/findings/{case['id']}"
    decision(admin, case, "candidate", "open_evidence")
    evidence = b"synthetic observation without exploit content"
    response = admin.post(
        f"/api{path}/evidence",
        files={"file": ("notes.txt", evidence)},
        data={"description": "Private synthetic review notes"},
    )
    assert response.status_code == 201, response.text
    evidence_id = response.json()["id"]
    assert (
        admin.post(
            f"/api{path}/evidence",
            files={"file": ("other.txt", evidence)},
            data={"description": "Duplicate"},
        ).status_code
        == 409
    )
    with Session(connect(config.database_url)) as db:
        assert db.get(EvidenceBlob, evidence_id).ciphertext != evidence
    with TestClient(create_app(config)) as anonymous:
        assert anonymous.get(f"/api/evidence/{evidence_id}/file").status_code == 401
    assert admin.get(f"/api/evidence/{evidence_id}/file").content == evidence
    decision(admin, case, "evidence_pending", "submit_evidence", expected=422)
    decision(
        admin, case, "evidence_pending", "submit_evidence", evidence_id=evidence_id
    )
    decision(admin, case, "evidence_review", "sufficient", evidence_id=evidence_id)
    decision(admin, case, "validation_pending", "approve_validation_record")
    decision(admin, case, "validation_approved", "recorded", evidence_id=evidence_id)
    decision(
        admin,
        case,
        "independent_verification",
        "supported",
        expected=403,
        evidence_id=evidence_id,
    )
    decision(
        reviewer, case, "independent_verification", "supported", evidence_id=evidence_id
    )
    decision(admin, case, "false_positive_review", "cleared")
    decision(admin, case, "duplicate_review", "no_public_match_found", expected=422)
    decision(
        admin,
        case,
        "duplicate_review",
        "no_public_match_found",
        source="Internal records reviewed",
    )
    decision(
        admin,
        case,
        "severity_assessment",
        "assessed",
        severity="undetermined",
        uncertainty="Impact requires more context",
        prerequisites="Known release",
        evidence_id=evidence_id,
    )
    decision(admin, case, "eligibility_review", "program_eligible")
    report = post(
        admin,
        f"{path}/report",
        {
            "environment": "Researcher notes",
            "remediation": "Review policy",
            "limitations": "Synthetic case",
            "disclosure": "Draft",
        },
    )
    assert report["snapshot"]["Independent verification"].startswith("Supported")
    post(
        admin,
        f"{path}/submission",
        {"external_reference": "test-123", "notes": "Manual record"},
        409,
    )
    draft = admin.get(f"/api/reports/{report['id']}/export/html")
    assert (
        "Draft disclosure" in draft.text
        and "&lt;script&gt;" in draft.text
        and "<script>" not in draft.text
    )
    assert admin.get(f"/api/reports/{report['id']}/export/md").text.startswith(
        "# Draft"
    )
    assert admin.get(f"/api/reports/{report['id']}/export/pdf").content.startswith(
        b"%PDF"
    )
    decision(reviewer, case, "report_quality_review", "passes")
    decision(admin, case, "awaiting_human_approval", "approve_report")
    submission = post(
        admin,
        f"{path}/submission",
        {"external_reference": "test-123", "notes": "Manual record"},
    )
    post(
        admin,
        f"/submissions/{submission['id']}/status",
        {"status": "accepted", "notes": "Program accepted"},
        200,
    )
    post(
        admin,
        f"/submissions/{submission['id']}/status",
        {"status": "reward_paid", "notes": "Premature"},
        409,
    )
    post(
        admin,
        f"/submissions/{submission['id']}/payments",
        {"amount_minor": 12500, "currency": "USD", "reference": "payment-1"},
    )
    post(
        admin,
        f"/submissions/{submission['id']}/status",
        {"status": "reward_paid", "notes": "Payment recorded"},
        200,
    )
    post(
        admin,
        f"/submissions/{submission['id']}/status",
        {"status": "closed", "notes": "Complete"},
        200,
    )
    assert admin.get("/api/overview").json()["earnings_minor"] == {"USD": 12500}
    assert admin.get("/api/overview").json()["metrics"]["accepted"] == 1
    assert admin.get(f"/api{path}").json()["status"] == "closed"


@pytest.mark.parametrize("case", ["unverified", "excluded", "stale"])
def test_rules_fail_closed(config, clients, case):
    admin, _ = clients
    _, _, _, grant, _ = setup_case(
        admin, verified=case != "unverified", excluded=case == "excluded"
    )
    if case == "stale":
        with Session(connect(config.database_url)) as db, db.begin():
            db.get(Rule, grant["rule_id"]).verified_at = now() - timedelta(days=200)
    post(admin, "/authorizations", grant, 403)


def test_scope_revocation_emergency_and_wrong_asset(clients):
    admin, reviewer = clients
    program, definition, asset, grant, category = setup_case(admin, web=True)
    approval, job, request = authorized_job(admin, asset, grant)
    other = post(
        admin,
        "/engines/web/assets",
        {
            "program_id": program["id"],
            "name": "Separate asset",
            "ecosystem": "api",
            "version": "1.0",
            "origin": "https://example.org",
        },
    )
    post(
        admin,
        "/jobs",
        {**request, "asset_id": other["id"], "idempotency_key": "bad"},
        403,
    )
    post(
        reviewer,
        "/programs",
        {"name": "Unauthorized", "url": "https://example.org"},
        403,
    )
    assert admin.put("/api/control", json={"stopped": True}).status_code == 200
    assert admin.get("/api/overview").json()["jobs"] == {"paused": 1}
    post(admin, f"/jobs/{job['id']}/actions", {"action": "resume"}, 423)
    assert admin.put("/api/control", json={"stopped": False}).status_code == 200
    post(admin, f"/jobs/{job['id']}/actions", {"action": "resume"}, 200)
    case = finding(admin, job, category)
    replacement = post(
        admin, f"/programs/{program['id']}/rules", {**definition, "version": "v2"}
    )
    decision(admin, case, "candidate", "open_evidence", expected=403)
    post(admin, f"/authorizations/{approval['id']}/revoke", {}, 200)
    assert admin.get("/api/records/jobs").json()[0]["status"] == "cancelled"
    renewed = post(admin, "/authorizations", {**grant, "rule_id": replacement["id"]})
    response = admin.put(
        f"/api/jobs/{job['id']}/authorization", json={"authorization_id": renewed["id"]}
    )
    assert response.status_code == 200
    assert response.json()["status"] == "cancelled"
    decision(admin, case, "candidate", "open_evidence")


def test_timeout_retry_and_csrf(config, clients):
    admin, _ = clients
    _, _, asset, grant, _ = setup_case(admin)
    _, job, _ = authorized_job(admin, asset, grant)
    with Session(connect(config.database_url)) as db, db.begin():
        db.get(Job, job["id"]).deadline = now() - timedelta(hours=1)
    post(admin, f"/jobs/{job['id']}/actions", {"action": "retry"}, 200)
    with TestClient(create_app(config)) as client:
        signin(client)
        del client.headers["X-CSRF-Token"]
        assert client.put("/api/control", json={"stopped": True}).status_code == 403


def test_evidence_tamper_is_detected(config, clients):
    admin, _ = clients
    _, _, asset, grant, category = setup_case(admin)
    _, job, _ = authorized_job(admin, asset, grant)
    case = finding(admin, job, category)
    response = admin.post(
        f"/api/findings/{case['id']}/evidence",
        files={"file": ("notes.txt", b"notes")},
        data={"description": "Synthetic"},
    )
    assert response.status_code == 201, response.text
    evidence_id = response.json()["id"]
    with Session(connect(config.database_url)) as db, db.begin():
        db.get(EvidenceBlob, evidence_id).ciphertext = b"modified"
    assert admin.get(f"/api/evidence/{evidence_id}/file").status_code == 409
