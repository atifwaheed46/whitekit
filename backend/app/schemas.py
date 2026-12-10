from datetime import datetime
from typing import Annotated, Literal

from pydantic import (
    AnyHttpUrl,
    BaseModel,
    ConfigDict,
    EmailStr,
    Field,
    StringConstraints,
)

Label = Annotated[
    str, StringConstraints(strip_whitespace=True, min_length=1, max_length=160)
]
Notes = Annotated[
    str, StringConstraints(strip_whitespace=True, min_length=1, max_length=6000)
]
RecordId = Annotated[
    str, StringConstraints(pattern=r"^[0-9a-f]{8}-(?:[0-9a-f]{4}-){3}[0-9a-f]{12}$")
]
Ecosystem = Literal[
    "wordpress_plugin",
    "wordpress_theme",
    "wordpress_core",
    "npm",
    "dependency",
    "web",
    "api",
]


class Input(BaseModel):
    model_config = ConfigDict(extra="forbid")


class Login(Input):
    email: EmailStr
    password: str = Field(min_length=1, max_length=256)


class ProgramInput(Input):
    name: Label
    url: AnyHttpUrl


class RuleInput(Input):
    version: Label
    source_url: AnyHttpUrl
    verified: bool = False
    allowed_ecosystems: list[Ecosystem] = Field(min_length=1, max_length=7)
    excluded_targets: list[
        Annotated[
            str, StringConstraints(strip_whitespace=True, min_length=1, max_length=500)
        ]
    ] = Field(default_factory=list, max_length=100)
    eligible_categories: list[Label] = Field(default_factory=list, max_length=48)
    limitations: Notes
    reporting_requirements: Notes


class SoftwareInput(Input):
    program_id: RecordId
    ecosystem: Literal[
        "wordpress_plugin", "wordpress_theme", "wordpress_core", "npm", "dependency"
    ]
    name: Label
    identifier: Annotated[
        str,
        StringConstraints(
            strip_whitespace=True,
            pattern=r"^(?:@[a-z0-9][a-z0-9._-]*/)?[a-z0-9][a-z0-9._-]{0,127}$",
            max_length=160,
        ),
    ]
    version: Label


class WebInput(Input):
    program_id: RecordId
    ecosystem: Literal["web", "api"]
    name: Label
    origin: AnyHttpUrl
    version: Label


class AuthorizationInput(Input):
    asset_id: RecordId
    rule_id: RecordId
    basis: Notes
    expires_at: datetime


class JobInput(Input):
    asset_id: RecordId
    authorization_id: RecordId
    title: Label
    idempotency_key: Label
    priority: int = Field(default=3, ge=1, le=5)
    timeout_hours: int = Field(default=48, ge=1, le=720)


class JobAction(Input):
    action: Literal["start", "pause", "resume", "cancel", "complete", "retry"]
    timeout_hours: int = Field(default=48, ge=1, le=720)


class JobAuthorization(Input):
    authorization_id: RecordId


class FindingInput(Input):
    job_id: RecordId
    title: Label
    category: Label
    summary: Notes


class ReviewInput(Input):
    expected_status: Label
    decision: Label
    rationale: Notes
    evidence_ids: list[RecordId] = Field(default_factory=list, max_length=20)
    source: Label | None = None
    cwe: Annotated[str, StringConstraints(pattern=r"^CWE-[1-9][0-9]{0,5}$")] | None = (
        None
    )
    cvss_version: Literal["3.1", "4.0"] | None = None
    severity: (
        Literal["none", "low", "medium", "high", "critical", "undetermined"] | None
    ) = None
    prerequisites: Notes | None = None
    uncertainty: Notes | None = None


class ReportInput(Input):
    remediation: Notes
    environment: Notes
    limitations: Notes
    disclosure: Notes


class SubmissionInput(Input):
    external_reference: Annotated[
        str, StringConstraints(strip_whitespace=True, min_length=1, max_length=250)
    ]
    notes: Notes


class SubmissionUpdate(Input):
    status: Literal[
        "awaiting_triage",
        "under_review",
        "needs_more_information",
        "accepted",
        "rejected",
        "duplicate",
        "resolved",
        "cve_assigned",
        "reward_pending",
        "reward_paid",
        "closed",
    ]
    notes: Notes


class PaymentInput(Input):
    amount_minor: int = Field(gt=0, le=2_000_000_000)
    currency: Annotated[str, StringConstraints(pattern=r"^[A-Z]{3}$")]
    reference: Label


class MemoryInput(Input):
    finding_id: RecordId | None = None
    category: Literal[
        "false_positive",
        "duplicate",
        "accepted_feedback",
        "rejected_feedback",
        "evidence_quality",
        "reporting",
        "agent_observation",
        "benchmark",
        "general",
    ]
    note: Notes


class StopInput(Input):
    stopped: bool


class AgentInput(Input):
    enabled: bool = True
    model: Label
    budget_micros: int = Field(ge=0, le=1_000_000_000)
    timeout_seconds: int = Field(ge=1, le=30)


class AgentRequest(Input):
    finding_id: RecordId


class AgentOutput(Input):
    decision: Literal[
        "ready_for_human_review",
        "missing_evidence",
        "missing_review",
        "insufficient_information",
    ]
