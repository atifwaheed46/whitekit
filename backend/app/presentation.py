from datetime import datetime, timezone
from typing import Any

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.models import (
    Agent,
    AgentRun,
    Asset,
    Audit,
    Authorization,
    Evidence,
    Finding,
    Job,
    Memory,
    Notification,
    Payment,
    Program,
    Report,
    Review,
    Rule,
    Submission,
    SubmissionEvent,
)

_FIELDS = {
    Program: "name url",
    Rule: "program_id version source_url verified_at verified_by allowed_ecosystems excluded_targets eligible_categories limitations reporting_requirements",
    Asset: "program_id engine ecosystem name identifier version",
    Authorization: "asset_id rule_id approved_by basis expires_at revoked_at",
    Job: "asset_id authorization_id created_by title status priority deadline retries",
    Finding: "job_id title category summary status updated_at",
    Evidence: "finding_id uploaded_by name description sha256 size",
    Review: "finding_id reviewer_id stage decision rationale evidence_ids details",
    Report: "finding_id created_by revision snapshot approved_by approved_at",
    Submission: "finding_id report_id external_reference status",
    SubmissionEvent: "submission_id actor_id status notes",
    Payment: "submission_id recorded_by amount_minor currency reference",
    Memory: "finding_id actor_id category note",
    Audit: "actor_id action object_id details",
    Notification: "kind status attempts available_at delivered_at",
    Agent: "slug version name engine enabled model budget_micros timeout_seconds",
    AgentRun: "agent_id finding_id actor_id status provider reserved_micros estimated_micros input_tokens output_tokens result",
}


def view(entry: Any) -> dict[str, Any]:
    fields = ["id", "created_at", *_FIELDS[type(entry)].split()]
    result = {field: getattr(entry, field) for field in fields}
    return {
        key: value.replace(tzinfo=timezone.utc)
        if isinstance(value, datetime)
        else value
        for key, value in result.items()
    }


def finding_view(db: Session, finding: Finding) -> dict[str, Any]:
    job = db.get(Job, finding.job_id)
    asset = db.get(Asset, job.asset_id) if job else None
    program = db.get(Program, asset.program_id) if asset else None
    severity = db.scalar(
        select(Review)
        .where(
            Review.finding_id == finding.id,
            Review.stage == "severity_assessment",
            Review.decision == "assessed",
        )
        .order_by(Review.created_at.desc())
        .limit(1)
    )
    return {
        **view(finding),
        "asset": view(asset) if asset else None,
        "program_name": program.name if program else "",
        "severity": severity.details.get("severity") if severity else None,
    }


def grouped(db: Session, column: Any) -> dict[str, int]:
    return dict(
        db.execute(select(column, func.count()).group_by(column)).tuples().all()
    )


def workflow_metrics(db: Session, spend: int) -> dict[str, int | float | None]:
    decisions = {
        (stage, decision): count
        for stage, decision, count in db.execute(
            select(
                Review.stage,
                Review.decision,
                func.count(func.distinct(Review.finding_id)),
            ).group_by(Review.stage, Review.decision)
        ).tuples()
    }
    outcomes = dict(
        db.execute(
            select(
                SubmissionEvent.status,
                func.count(func.distinct(SubmissionEvent.submission_id)),
            )
            .where(SubmissionEvent.status.in_(("accepted", "rejected", "duplicate")))
            .group_by(SubmissionEvent.status)
        )
        .tuples()
        .all()
    )
    accepted = outcomes.get("accepted", 0)
    rejected = outcomes.get("rejected", 0)
    duplicates = outcomes.get("duplicate", 0)

    def count(stage: str, decision: str) -> int:
        return decisions.get((stage, decision), 0)

    def ratio(numerator: int, denominator: int) -> float | None:
        return round(numerator / denominator * 100, 1) if denominator else None

    approved = (
        db.execute(
            select(Finding.created_at, func.min(Report.approved_at))
            .join(Report, Report.finding_id == Finding.id)
            .where(Report.approved_at.is_not(None))
            .group_by(Finding.id, Finding.created_at)
        )
        .tuples()
        .all()
    )
    avg_hours = (
        round(
            sum(
                (end - start).total_seconds()
                for start, end in approved
                if end is not None
            )
            / len(approved)
            / 3600,
            1,
        )
        if approved
        else None
    )
    verification = sum(
        count("independent_verification", decision)
        for decision in ("supported", "unsupported", "insufficient")
    )
    model_runs = grouped(db, AgentRun.status)
    recorded = count("validation_approved", "recorded")
    sufficient = count("evidence_review", "sufficient")
    false_positive = count("false_positive_review", "false_positive")

    return {
        "accepted": accepted,
        "rejected": rejected,
        "duplicates": duplicates,
        "validated_rate": ratio(
            recorded, recorded + count("validation_approved", "failed")
        ),
        "false_positive_rate": ratio(
            false_positive, false_positive + count("false_positive_review", "cleared")
        ),
        "evidence_completeness": ratio(
            sufficient, sufficient + count("evidence_review", "insufficient")
        ),
        "acceptance_rate": ratio(accepted, accepted + rejected + duplicates),
        "duplicate_rate": ratio(duplicates, accepted + rejected + duplicates),
        "average_approval_hours": avg_hours,
        "agent_reliability": ratio(
            model_runs.get("completed", 0),
            sum(
                model_runs.get(status, 0)
                for status in ("completed", "failed", "unconfirmed")
            ),
        ),
        "approval_frequency": ratio(
            len(approved), count("report_quality_review", "passes")
        ),
        "micros_per_verified_case": round(spend / verification)
        if verification
        else None,
        "micros_per_accepted_submission": round(spend / accepted) if accepted else None,
    }
