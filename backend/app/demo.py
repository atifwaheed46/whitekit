import hashlib
import os
import secrets
from datetime import timedelta

from cryptography.hazmat.primitives.ciphers.aead import AESGCM
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.agents import seed_agents
from app.config import DEMO_EMAIL, Settings
from app.models import (
    Asset,
    Authorization,
    Evidence,
    EvidenceBlob,
    Finding,
    Job,
    Memory,
    Program,
    Review,
    Rule,
    User,
    now,
)
from app.security import PASSWORDS
from app.workflow import audit, record

CASES = [
    (
        "Cross-account access to draft folders",
        "Broken access control",
        "template-garden",
        "independent_verification",
        "high",
    ),
    (
        "Unredacted metadata in activity digest",
        "Sensitive information disclosure",
        "activity-digest",
        "evidence_review",
        None,
    ),
    (
        "Role checks for archived workspaces",
        "API authorization",
        "workspace-api",
        "awaiting_human_approval",
        "medium",
    ),
    (
        "Session timeout after role changes",
        "Session management",
        "preview-studio",
        "duplicate_review",
        "low",
    ),
    (
        "Attachment extension handling",
        "Insecure file handling",
        "media-toolbox",
        "validation_pending",
        None,
    ),
    (
        "Settings endpoint access review",
        "Missing authorization",
        "media-toolbox",
        "candidate",
        None,
    ),
    (
        "Dependency advisory applicability",
        "Dependency security weaknesses",
        "template-garden",
        "eligibility_review",
        "low",
    ),
    (
        "Review of scheduled job controls",
        "Privilege escalation",
        "activity-digest",
        "candidate",
        None,
    ),
]


def seed_demo(db: Session, config: Settings) -> None:
    if db.scalar(select(User.id).limit(1)):
        return
    seed_agents(db, config)
    user = record(
        db,
        User(
            email=DEMO_EMAIL,
            password_hash=PASSWORDS.hash(secrets.token_urlsafe(32)),
            role="admin",
        ),
    )
    verifier = record(
        db,
        User(
            email="reviewer@whitekit.test",
            password_hash=PASSWORDS.hash(secrets.token_urlsafe(32)),
            role="researcher",
        ),
    )
    software_program = record(
        db,
        Program(name="Example Software Program", url="https://software.example.test/"),
    )
    web_program = record(
        db, Program(name="Example Web Program", url="https://example.test/")
    )
    assets = {}
    current = now()
    for program, allowed in (
        (software_program, ["wordpress_plugin", "npm"]),
        (web_program, ["api", "web"]),
    ):
        rule = record(
            db,
            Rule(
                program_id=program.id,
                version="Demo rules v1",
                source_url="https://example.test/synthetic-rules",
                verified_at=current,
                verified_by=user.id,
                allowed_ecosystems=allowed,
                excluded_targets=[],
                eligible_categories=[item[1] for item in CASES],
                limitations="Synthetic records for the product demo.",
                reporting_requirements="A documented review, supporting evidence, and a remediation recommendation.",
            ),
        )
        identifiers = (
            ("template-garden", "activity-digest", "media-toolbox")
            if program == software_program
            else ("workspace-api", "preview-studio")
        )
        for index, slug in enumerate(identifiers):
            engine = "software" if program == software_program else "web"
            asset = record(
                db,
                Asset(
                    program_id=program.id,
                    engine=engine,
                    ecosystem=allowed[index % len(allowed)],
                    name=slug.replace("-", " ").title(),
                    identifier=slug
                    if engine == "software"
                    else f"https://{slug}.example.test",
                    version=("2.4.1", "1.8.0", "3.2.0")[index],
                ),
            )
            permission = record(
                db,
                Authorization(
                    asset_id=asset.id,
                    rule_id=rule.id,
                    approved_by=user.id,
                    basis="Demo authorization for synthetic case records.",
                    expires_at=current + timedelta(days=30),
                ),
            )
            assets[slug] = record(
                db,
                Job(
                    asset_id=asset.id,
                    authorization_id=permission.id,
                    created_by=user.id,
                    idempotency_key=f"demo-{slug}",
                    title=f"{asset.name} evidence review",
                    status="running" if index < 2 else "completed",
                    priority=5 - index,
                    deadline=current + timedelta(days=5),
                ),
            )
    for index, (title, category, slug, status, severity) in enumerate(CASES):
        created = current - timedelta(days=[0, 0, 1, 2, 2, 4, 5, 6][index])
        finding = record(
            db,
            Finding(
                job_id=assets[slug].id,
                created_by=user.id,
                title=title,
                category=category,
                summary="Synthetic case created to show review status, evidence intake, and change history.",
                status=status,
                created_at=created,
                updated_at=current - timedelta(hours=index * 3),
            ),
        )
        data = f"Synthetic evidence for {title}. This file contains demonstration notes.".encode()
        evidence = record(
            db,
            Evidence(
                finding_id=finding.id,
                uploaded_by=user.id,
                name="review-notes.txt",
                description="Synthetic reviewer notes.",
                sha256=hashlib.sha256(data).hexdigest(),
                size=len(data),
                created_at=created,
            ),
        )
        nonce = os.urandom(12)
        db.add(
            EvidenceBlob(
                evidence_id=evidence.id,
                nonce=nonce,
                ciphertext=AESGCM(config.evidence_key).encrypt(
                    nonce, data, evidence.id.encode()
                ),
            )
        )
        if severity:
            db.add(
                Review(
                    finding_id=finding.id,
                    reviewer_id=verifier.id,
                    stage="severity_assessment",
                    decision="assessed",
                    rationale="Demonstration assessment.",
                    evidence_ids=[evidence.id],
                    details={"severity": severity},
                    created_at=created,
                )
            )
        if status == "awaiting_human_approval":
            from app.models import Report

            db.add(
                Report(
                    finding_id=finding.id,
                    created_by=user.id,
                    revision=1,
                    snapshot={
                        "Title": title,
                        "Executive summary": finding.summary,
                        "Research limitations": "Demonstration report.",
                    },
                )
            )
        action = {
            "independent_verification": "finding.transition",
            "evidence_review": "evidence.uploaded",
            "awaiting_human_approval": "report.revision_created",
            "duplicate_review": "finding.transition",
            "validation_pending": "finding.transition",
        }.get(status, "finding.created")
        audit(db, user, action, finding.id, title=title, to=status)
        event = next(item for item in reversed(list(db.new)) if hasattr(item, "action"))
        event.created_at = current - timedelta(minutes=12 + index * 41)
    db.add(
        Memory(
            actor_id=user.id,
            finding_id=None,
            category="reporting",
            note="Include release verification and the scope rules revision in every disclosure draft.",
        )
    )
