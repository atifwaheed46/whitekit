import re
from datetime import datetime, timedelta, timezone
from typing import TypeVar

from fastapi import HTTPException
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.config import Settings
from app.models import (
    Asset,
    Audit,
    Authorization,
    Base,
    Control,
    Evidence,
    Finding,
    Job,
    Notification,
    Report,
    Review,
    Rule,
    User,
    now,
)
from app.schemas import JobAction, JobInput, ReviewInput, WebInput

T = TypeVar("T", bound=Base)

SOFTWARE_CATEGORIES = (
    "SQL injection",
    "Cross-site scripting",
    "Broken access control",
    "Missing authorization",
    "Privilege escalation",
    "Authentication weaknesses",
    "Insecure file handling",
    "Path traversal",
    "Arbitrary file access",
    "Insecure deserialization",
    "Code execution",
    "Cross-site request forgery",
    "Server-side request forgery",
    "Prototype pollution",
    "Dependency security weaknesses",
    "Sensitive information disclosure",
    "Cryptographic weaknesses",
    "Business logic weaknesses",
)
WEB_CATEGORIES = (
    "Broken access control",
    "IDOR",
    "BOLA",
    "Authentication weaknesses",
    "Session management",
    "OAuth security",
    "JWT security",
    "Cross-site scripting",
    "SQL injection",
    "API authorization",
    "Mass assignment",
    "Business logic weaknesses",
    "Race conditions",
    "CORS misconfiguration",
    "Information disclosure",
    "GraphQL security",
    "Server-side request forgery",
    "Server-side template injection",
    "Browser security",
)

TRANSITIONS: dict[str, dict[str, str]] = {
    "candidate": {"open_evidence": "evidence_pending"},
    "evidence_pending": {"submit_evidence": "evidence_review"},
    "evidence_review": {
        "sufficient": "validation_pending",
        "insufficient": "insufficient_evidence",
    },
    "validation_pending": {"approve_validation_record": "validation_approved"},
    "validation_approved": {
        "recorded": "independent_verification",
        "failed": "validation_failed",
    },
    "independent_verification": {
        "supported": "false_positive_review",
        "unsupported": "invalid",
        "insufficient": "insufficient_evidence",
    },
    "false_positive_review": {
        "cleared": "duplicate_review",
        "false_positive": "invalid",
    },
    "duplicate_review": {
        "no_public_match_found": "severity_assessment",
        "public_match": "ineligible",
        "uncertain": "needs_researcher_review",
    },
    "severity_assessment": {"assessed": "eligibility_review"},
    "eligibility_review": {
        "program_eligible": "report_draft",
        "bounty_eligible": "report_draft",
        "technically_valid": "needs_researcher_review",
        "unknown": "needs_researcher_review",
        "ineligible": "ineligible",
        "out_of_scope": "out_of_scope",
    },
    "report_quality_review": {
        "passes": "awaiting_human_approval",
        "changes_required": "report_draft",
    },
    "awaiting_human_approval": {
        "approve_report": "approved_for_manual_submission",
        "changes_required": "report_draft",
    },
    "insufficient_evidence": {"reopen": "evidence_pending"},
    "validation_failed": {"reopen": "evidence_pending"},
    "needs_researcher_review": {"reopen": "evidence_pending"},
}
DECISION_EVIDENCE = {
    "submit_evidence",
    "sufficient",
    "recorded",
    "supported",
    "assessed",
}
LOCKED = {
    "submitted",
    "accepted",
    "rejected",
    "duplicate",
    "reward_tracking",
    "closed",
    "cancelled",
}
WRITABLE_EVIDENCE = {
    "candidate",
    "evidence_pending",
    "evidence_review",
    "validation_pending",
    "validation_approved",
    "insufficient_evidence",
    "validation_failed",
    "needs_researcher_review",
}


def fail(code: int, message: str) -> HTTPException:
    return HTTPException(code, message)


def get(db: Session, model: type[T], identifier: str | int) -> T:
    entry = db.get(model, identifier)
    if entry is None:
        raise fail(404, "Record not found")
    return entry


def record(db: Session, entry: T) -> T:
    db.add(entry)
    db.flush()
    return entry


def audit(
    db: Session, actor: User | None, action: str, object_id: str, **details: str
) -> None:
    db.add(
        Audit(
            actor_id=actor.id if actor else None,
            action=action,
            object_id=object_id,
            details=details,
        )
    )


def notify(db: Session, settings: Settings, key: str, kind: str) -> None:
    if settings.demo or not settings.telegram_token or not settings.telegram_chat:
        return
    if db.scalar(select(Notification.id).where(Notification.event_key == key)) is None:
        db.add(Notification(event_key=key, kind=kind, status="pending"))


def lock_control(db: Session, *, require_running: bool = True) -> Control:
    control = db.scalar(select(Control).where(Control.id == 1).with_for_update())
    if control is None:
        raise fail(503, "Apply database migrations before writing")
    if require_running and control.stopped:
        raise fail(423, "Emergency stop is active")
    return control


def utc_naive(value: datetime) -> datetime:
    if value.tzinfo is None:
        raise fail(422, "Use an ISO timestamp with timezone")
    return value.astimezone(timezone.utc).replace(tzinfo=None)


def web_origin(data: WebInput) -> str:
    value = data.origin
    if (
        value.username
        or value.password
        or value.path not in {"", "/"}
        or value.query is not None
        or value.fragment is not None
    ):
        raise fail(
            422,
            "Enter an origin with a scheme and host, without credentials, path, query, or fragment",
        )
    origin = str(value).removesuffix("/")
    if len(origin) > 500:
        raise fail(422, "The application origin exceeds 500 characters")
    return origin


def source_url(value: str) -> str:
    if not value.startswith("https://") or "@" in value.split("/", 3)[2]:
        raise fail(422, "An HTTPS rules source without credentials is required")
    if len(value) > 500:
        raise fail(422, "The rules source exceeds 500 characters")
    return value


def rule_status(db: Session, rule: Rule, settings: Settings) -> str:
    current = db.scalar(
        select(Rule.id)
        .where(Rule.program_id == rule.program_id)
        .order_by(Rule.created_at.desc(), Rule.id.desc())
        .limit(1)
    )
    if rule.id != current:
        return "superseded"
    if not rule.verified_at:
        return "unverified"
    if rule.verified_at < now() - timedelta(days=settings.rule_max_age_days):
        return "stale"
    return "verified"


def check_rule(db: Session, asset: Asset, rule: Rule, settings: Settings) -> None:
    status = rule_status(db, rule, settings)
    if rule.program_id != asset.program_id or status == "superseded":
        raise fail(403, "Use the current rules revision for this program")
    if status != "verified":
        raise fail(403, "Current program rules require researcher verification")
    if asset.ecosystem not in rule.allowed_ecosystems:
        raise fail(403, "This ecosystem is outside the recorded rules")
    excluded = {target.casefold().rstrip("/") for target in rule.excluded_targets}
    if asset.identifier.casefold().rstrip("/") in excluded:
        raise fail(403, "This asset is excluded by the recorded rules")


def check_authorization(
    db: Session, asset: Asset, authorization_id: str, settings: Settings
) -> Rule:
    approval = get(db, Authorization, authorization_id)
    if (
        approval.asset_id != asset.id
        or approval.revoked_at
        or approval.expires_at <= now()
    ):
        raise fail(
            403, "A current authorization for this exact asset and release is required"
        )
    rule = get(db, Rule, approval.rule_id)
    check_rule(db, asset, rule, settings)
    return rule


def job_scope(db: Session, job: Job, config: Settings) -> tuple[Asset, Rule]:
    asset = get(db, Asset, job.asset_id)
    return asset, check_authorization(db, asset, job.authorization_id, config)


def expire_jobs(db: Session) -> None:
    expired = db.scalars(
        select(Job).where(
            Job.deadline <= now(), Job.status.in_(("queued", "running", "paused"))
        )
    ).all()
    for job in expired:
        job.status = "timed_out"
        audit(db, None, "job.timed_out", job.id)


def create_job(db: Session, user: User, data: JobInput, config: Settings) -> Job:
    lock_control(db)
    asset = get(db, Asset, data.asset_id)
    check_authorization(db, asset, data.authorization_id, config)
    existing = db.scalar(
        select(Job).where(
            Job.created_by == user.id, Job.idempotency_key == data.idempotency_key
        )
    )
    if existing:
        if (
            existing.asset_id,
            existing.authorization_id,
            existing.title,
            existing.priority,
        ) != (data.asset_id, data.authorization_id, data.title, data.priority):
            raise fail(
                409, "Idempotency key is already associated with a different job"
            )
        return existing
    job = record(
        db,
        Job(
            asset_id=asset.id,
            authorization_id=data.authorization_id,
            created_by=user.id,
            idempotency_key=data.idempotency_key,
            title=data.title,
            status="queued",
            priority=data.priority,
            deadline=now() + timedelta(hours=data.timeout_hours),
        ),
    )
    audit(db, user, "job.created", job.id)
    return job


def act_on_job(
    db: Session, user: User, job: Job, data: JobAction, config: Settings
) -> None:
    lock_control(db, require_running=data.action != "cancel")
    expire_jobs(db)
    transitions = {
        "start": ({"queued"}, "running"),
        "pause": ({"running"}, "paused"),
        "resume": ({"paused"}, "running"),
        "cancel": ({"queued", "paused", "running", "timed_out"}, "cancelled"),
        "complete": ({"running"}, "completed"),
        "retry": ({"timed_out"}, "queued"),
    }
    allowed, next_status = transitions[data.action]
    if job.status not in allowed:
        raise fail(409, "Job action is unavailable in this state")
    if data.action not in {"cancel", "pause"}:
        job_scope(db, job, config)
    if next_status == "running":
        count = db.scalar(
            select(func.count()).select_from(Job).where(Job.status == "running")
        )
        if (count or 0) >= config.max_running_jobs:
            raise fail(409, "Concurrent review job limit reached")
    if data.action == "retry":
        if job.retries >= 2:
            raise fail(409, "Job retry limit reached")
        job.retries += 1
        job.deadline = now() + timedelta(hours=data.timeout_hours)
    previous = job.status
    job.status = next_status
    event = record(
        db,
        Audit(
            actor_id=user.id,
            action="job.transition",
            object_id=job.id,
            details={"from": previous, "to": next_status},
        ),
    )
    if next_status == "completed":
        notify(db, config, event.id, "job_completed")


def stop_jobs(db: Session, user: User, stopped: bool, settings: Settings) -> None:
    state = lock_control(db, require_running=False)
    if state.stopped == stopped:
        return
    state.stopped = stopped
    if stopped:
        jobs = db.scalars(select(Job).where(Job.status == "running")).all()
        for job in jobs:
            job.status = "paused"
            audit(
                db,
                user,
                "job.transition",
                job.id,
                **{"from": "running", "to": "paused"},
            )
    event = record(
        db,
        Audit(
            actor_id=user.id,
            action="control.changed",
            object_id="control",
            details={"stopped": str(stopped)},
        ),
    )
    if stopped:
        notify(db, settings, event.id, "emergency_stop")


def latest_report(db: Session, finding_id: str) -> Report | None:
    return db.scalar(
        select(Report)
        .where(Report.finding_id == finding_id)
        .order_by(Report.revision.desc())
        .limit(1)
    )


def options(finding: Finding) -> list[str]:
    if finding.status in LOCKED:
        return []
    if finding.status == "on_hold":
        return ["resume", "cancel"]
    return [*TRANSITIONS.get(finding.status, {}), "hold", "cancel"]


def transition(
    db: Session, actor: User, finding: Finding, data: ReviewInput, config: Settings
) -> None:
    passive_action = data.decision in {"hold", "cancel", "out_of_scope"}
    lock_control(db, require_running=not passive_action)
    if finding.status != data.expected_status or data.decision not in options(finding):
        raise fail(409, "Finding has changed or the decision is unavailable")
    previous = finding.status
    job = get(db, Job, finding.job_id)
    rule = None
    if not passive_action:
        _, rule = job_scope(db, job, config)
    if data.decision in DECISION_EVIDENCE and not data.evidence_ids:
        raise fail(422, "This decision requires evidence references")
    if len(set(data.evidence_ids)) != len(data.evidence_ids):
        raise fail(422, "Each evidence record can be referenced only once")
    for evidence_id in data.evidence_ids:
        if get(db, Evidence, evidence_id).finding_id != finding.id:
            raise fail(422, "Evidence must belong to this finding")
    if (
        previous == "independent_verification"
        and data.decision in TRANSITIONS[previous]
    ):
        validator = db.scalar(
            select(Review.reviewer_id)
            .where(
                Review.finding_id == finding.id,
                Review.stage == "validation_approved",
                Review.decision == "recorded",
            )
            .order_by(Review.created_at.desc())
            .limit(1)
        )
        if actor.id in {finding.created_by, validator}:
            raise fail(403, "An independent reviewer must record this decision")
    if (
        previous == "duplicate_review"
        and data.decision in TRANSITIONS[previous]
        and not data.source
    ):
        raise fail(422, "Document the public or internal records reviewed")
    if data.decision == "assessed":
        if not data.severity or not data.uncertainty or not data.prerequisites:
            raise fail(
                422, "Record severity or undetermined, prerequisites, and uncertainty"
            )
        if data.severity != "undetermined" and not (data.cwe and data.cvss_version):
            raise fail(422, "A CWE and CVSS version are required for assessed severity")
    if data.decision in {"program_eligible", "bounty_eligible"} and (
        rule is None
        or finding.category.casefold()
        not in {category.casefold() for category in rule.eligible_categories}
    ):
        raise fail(403, "The current rules do not list this category as eligible")
    if data.decision == "hold":
        finding.resume_status = previous
        next_status = "on_hold"
    elif data.decision == "resume":
        if finding.resume_status is None:
            raise fail(409, "No prior state was recorded")
        next_status = finding.resume_status
        finding.resume_status = None
    elif data.decision == "cancel":
        next_status = "cancelled"
    else:
        next_status = TRANSITIONS[previous][data.decision]
    details = data.model_dump(
        include={
            "source",
            "cwe",
            "cvss_version",
            "severity",
            "prerequisites",
            "uncertainty",
        },
        exclude_none=True,
    )
    if (
        previous in {"report_quality_review", "awaiting_human_approval"}
        and not passive_action
        and data.decision != "resume"
    ):
        report = latest_report(db, finding.id)
        if report is None:
            raise fail(409, "Prepare a report revision first")
        details["report_revision"] = str(report.revision)
        if data.decision == "approve_report":
            report.approved_at = now()
            report.approved_by = actor.id
    event = record(
        db,
        Review(
            finding_id=finding.id,
            reviewer_id=actor.id,
            stage=previous,
            decision=data.decision,
            rationale=data.rationale,
            evidence_ids=data.evidence_ids,
            details=details,
        ),
    )
    finding.status = next_status
    finding.updated_at = now()
    audit(
        db,
        actor,
        "finding.transition",
        finding.id,
        **{"from": previous, "to": next_status, "decision": data.decision},
    )
    alert = {
        "evidence_review": "finding_awaiting_review",
        "validation_pending": "approval_required",
        "validation_failed": "validation_failed",
        "awaiting_human_approval": "report_draft_ready",
    }.get(next_status)
    if alert:
        notify(db, config, event.id, alert)


def safe_filename(name: str) -> str:
    cleaned = re.sub(r"[^A-Za-z0-9._-]", "_", name.split("/")[-1].split("\\")[-1])
    return cleaned.lstrip(".")[:160] or "evidence.bin"


def stop_invalid_jobs(db: Session, authorization_id: str, actor: User) -> None:
    jobs = db.scalars(
        select(Job).where(
            Job.authorization_id == authorization_id,
            Job.status.in_(("queued", "running", "paused")),
        )
    ).all()
    for job in jobs:
        job.status = "cancelled"
        audit(db, actor, "job.scope_revoked", job.id)


def maintain_jobs(db: Session, config: Settings) -> None:
    lock_control(db, require_running=False)
    expire_jobs(db)
    for job in db.scalars(
        select(Job).where(Job.status.in_(("queued", "running", "paused")))
    ):
        try:
            job_scope(db, job, config)
        except HTTPException:
            job.status = "cancelled"
            audit(db, None, "job.scope_expired", job.id)
