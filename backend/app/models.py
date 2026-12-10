from datetime import datetime, timezone
from uuid import uuid4

from sqlalchemy import (
    JSON,
    DateTime,
    ForeignKey,
    LargeBinary,
    String,
    Text,
    UniqueConstraint,
)
from sqlalchemy.orm import DeclarativeBase, Mapped, mapped_column


def now() -> datetime:
    return datetime.now(timezone.utc).replace(tzinfo=None)


class Base(DeclarativeBase):
    pass


class Record:
    id: Mapped[str] = mapped_column(
        String(36), primary_key=True, default=lambda: str(uuid4())
    )
    created_at: Mapped[datetime] = mapped_column(DateTime, default=now)


class User(Record, Base):
    __tablename__ = "users"
    email: Mapped[str] = mapped_column(String(254), unique=True)
    password_hash: Mapped[str] = mapped_column(Text)
    role: Mapped[str] = mapped_column(String(20), default="researcher")


class Session(Record, Base):
    __tablename__ = "sessions"
    user_id: Mapped[str] = mapped_column(ForeignKey("users.id"), index=True)
    token_hash: Mapped[str] = mapped_column(String(64), unique=True)
    csrf: Mapped[str] = mapped_column(String(64))
    expires_at: Mapped[datetime] = mapped_column(index=True)


class Control(Base):
    __tablename__ = "control"
    id: Mapped[int] = mapped_column(primary_key=True)
    stopped: Mapped[bool] = mapped_column(default=False)


class Program(Record, Base):
    __tablename__ = "programs"
    name: Mapped[str] = mapped_column(String(120), unique=True)
    url: Mapped[str] = mapped_column(String(500))


class Rule(Record, Base):
    __tablename__ = "rules"
    __table_args__ = (UniqueConstraint("program_id", "version"),)
    program_id: Mapped[str] = mapped_column(ForeignKey("programs.id"), index=True)
    version: Mapped[str] = mapped_column(String(160))
    source_url: Mapped[str] = mapped_column(String(500))
    verified_at: Mapped[datetime | None]
    verified_by: Mapped[str | None] = mapped_column(ForeignKey("users.id"))
    allowed_ecosystems: Mapped[list[str]] = mapped_column(JSON)
    excluded_targets: Mapped[list[str]] = mapped_column(JSON)
    eligible_categories: Mapped[list[str]] = mapped_column(JSON)
    limitations: Mapped[str] = mapped_column(Text)
    reporting_requirements: Mapped[str] = mapped_column(Text)


class Asset(Record, Base):
    __tablename__ = "assets"
    __table_args__ = (
        UniqueConstraint("program_id", "engine", "identifier", "version"),
    )
    program_id: Mapped[str] = mapped_column(ForeignKey("programs.id"), index=True)
    engine: Mapped[str] = mapped_column(String(20), index=True)
    ecosystem: Mapped[str] = mapped_column(String(30))
    name: Mapped[str] = mapped_column(String(160))
    identifier: Mapped[str] = mapped_column(String(500))
    version: Mapped[str] = mapped_column(String(160))


class Authorization(Record, Base):
    __tablename__ = "authorizations"
    asset_id: Mapped[str] = mapped_column(ForeignKey("assets.id"), index=True)
    rule_id: Mapped[str] = mapped_column(ForeignKey("rules.id"), index=True)
    approved_by: Mapped[str] = mapped_column(ForeignKey("users.id"))
    basis: Mapped[str] = mapped_column(Text)
    expires_at: Mapped[datetime] = mapped_column(index=True)
    revoked_at: Mapped[datetime | None]


class Job(Record, Base):
    __tablename__ = "jobs"
    __table_args__ = (UniqueConstraint("created_by", "idempotency_key"),)
    asset_id: Mapped[str] = mapped_column(ForeignKey("assets.id"), index=True)
    authorization_id: Mapped[str] = mapped_column(ForeignKey("authorizations.id"))
    created_by: Mapped[str] = mapped_column(ForeignKey("users.id"))
    idempotency_key: Mapped[str] = mapped_column(String(160))
    title: Mapped[str] = mapped_column(String(160))
    status: Mapped[str] = mapped_column(String(24), index=True)
    priority: Mapped[int]
    deadline: Mapped[datetime]
    retries: Mapped[int] = mapped_column(default=0)


class Finding(Record, Base):
    __tablename__ = "findings"
    job_id: Mapped[str] = mapped_column(ForeignKey("jobs.id"), index=True)
    created_by: Mapped[str] = mapped_column(ForeignKey("users.id"))
    title: Mapped[str] = mapped_column(String(160))
    category: Mapped[str] = mapped_column(String(160))
    summary: Mapped[str] = mapped_column(Text)
    status: Mapped[str] = mapped_column(String(40), index=True)
    resume_status: Mapped[str | None] = mapped_column(String(40))
    updated_at: Mapped[datetime] = mapped_column(
        DateTime, default=now, index=True, onupdate=now
    )


class Evidence(Record, Base):
    __tablename__ = "evidence"
    __table_args__ = (UniqueConstraint("finding_id", "sha256"),)
    finding_id: Mapped[str] = mapped_column(ForeignKey("findings.id"), index=True)
    uploaded_by: Mapped[str] = mapped_column(ForeignKey("users.id"))
    name: Mapped[str] = mapped_column(String(180))
    description: Mapped[str] = mapped_column(Text)
    sha256: Mapped[str] = mapped_column(String(64))
    size: Mapped[int]


class EvidenceBlob(Base):
    __tablename__ = "evidence_blobs"
    evidence_id: Mapped[str] = mapped_column(
        ForeignKey("evidence.id"), primary_key=True
    )
    nonce: Mapped[bytes] = mapped_column(LargeBinary(12))
    ciphertext: Mapped[bytes] = mapped_column(LargeBinary)


class Review(Record, Base):
    __tablename__ = "reviews"
    finding_id: Mapped[str] = mapped_column(ForeignKey("findings.id"), index=True)
    reviewer_id: Mapped[str] = mapped_column(ForeignKey("users.id"))
    stage: Mapped[str] = mapped_column(String(40))
    decision: Mapped[str] = mapped_column(String(40))
    rationale: Mapped[str] = mapped_column(Text)
    evidence_ids: Mapped[list[str]] = mapped_column(JSON)
    details: Mapped[dict[str, str]] = mapped_column(JSON)


class Report(Record, Base):
    __tablename__ = "reports"
    __table_args__ = (UniqueConstraint("finding_id", "revision"),)
    finding_id: Mapped[str] = mapped_column(ForeignKey("findings.id"), index=True)
    created_by: Mapped[str] = mapped_column(ForeignKey("users.id"))
    revision: Mapped[int]
    snapshot: Mapped[dict[str, str]] = mapped_column(JSON)
    approved_by: Mapped[str | None] = mapped_column(ForeignKey("users.id"))
    approved_at: Mapped[datetime | None]


class Submission(Record, Base):
    __tablename__ = "submissions"
    finding_id: Mapped[str] = mapped_column(ForeignKey("findings.id"), unique=True)
    report_id: Mapped[str] = mapped_column(ForeignKey("reports.id"))
    external_reference: Mapped[str] = mapped_column(String(250))
    status: Mapped[str] = mapped_column(String(30), index=True)


class SubmissionEvent(Record, Base):
    __tablename__ = "submission_events"
    submission_id: Mapped[str] = mapped_column(ForeignKey("submissions.id"), index=True)
    actor_id: Mapped[str] = mapped_column(ForeignKey("users.id"))
    status: Mapped[str] = mapped_column(String(30))
    notes: Mapped[str] = mapped_column(Text)


class Payment(Record, Base):
    __tablename__ = "payments"
    __table_args__ = (UniqueConstraint("submission_id", "reference"),)
    submission_id: Mapped[str] = mapped_column(ForeignKey("submissions.id"), index=True)
    recorded_by: Mapped[str] = mapped_column(ForeignKey("users.id"))
    amount_minor: Mapped[int]
    currency: Mapped[str] = mapped_column(String(3))
    reference: Mapped[str] = mapped_column(String(160))


class Memory(Record, Base):
    __tablename__ = "memory"
    finding_id: Mapped[str | None] = mapped_column(
        ForeignKey("findings.id"), index=True
    )
    actor_id: Mapped[str] = mapped_column(ForeignKey("users.id"))
    category: Mapped[str] = mapped_column(String(40))
    note: Mapped[str] = mapped_column(Text)


class Audit(Record, Base):
    __tablename__ = "audit"
    actor_id: Mapped[str | None] = mapped_column(ForeignKey("users.id"), index=True)
    action: Mapped[str] = mapped_column(String(160), index=True)
    object_id: Mapped[str] = mapped_column(String(36), index=True)
    details: Mapped[dict[str, str]] = mapped_column(JSON)


class Notification(Record, Base):
    __tablename__ = "notifications"
    event_key: Mapped[str] = mapped_column(String(180), unique=True)
    kind: Mapped[str] = mapped_column(String(40))
    status: Mapped[str] = mapped_column(String(20), index=True)
    attempts: Mapped[int] = mapped_column(default=0)
    available_at: Mapped[datetime] = mapped_column(default=now, index=True)
    delivered_at: Mapped[datetime | None]


class Agent(Record, Base):
    __tablename__ = "agents"
    __table_args__ = (UniqueConstraint("slug", "version"),)
    slug: Mapped[str] = mapped_column(String(60))
    version: Mapped[int]
    name: Mapped[str] = mapped_column(String(120))
    engine: Mapped[str] = mapped_column(String(20))
    enabled: Mapped[bool] = mapped_column(default=True)
    model: Mapped[str] = mapped_column(String(160))
    budget_micros: Mapped[int]
    timeout_seconds: Mapped[int]


class AgentRun(Record, Base):
    __tablename__ = "agent_runs"
    agent_id: Mapped[str] = mapped_column(ForeignKey("agents.id"), index=True)
    finding_id: Mapped[str] = mapped_column(ForeignKey("findings.id"), index=True)
    actor_id: Mapped[str] = mapped_column(ForeignKey("users.id"))
    status: Mapped[str] = mapped_column(String(30), index=True)
    provider: Mapped[str] = mapped_column(String(30))
    reserved_micros: Mapped[int]
    estimated_micros: Mapped[int | None]
    input_tokens: Mapped[int | None]
    output_tokens: Mapped[int | None]
    result: Mapped[dict[str, str] | None] = mapped_column(JSON)
