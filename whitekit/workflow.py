import html
import json
import re
import sqlite3
from typing import Literal

from pydantic import Field, field_validator

from whitekit.artifacts import artifact
from whitekit.config import Config, Error, Label, StrictModel, Text
from whitekit.storage import blob, event, identifier, put_blob, required, running, stamp

REVIEW_STATES = (
    "candidate",
    "needs_context",
    "awaiting_validation",
    "insufficient_evidence",
    "false_positive",
    "known_issue",
    "potential_duplicate",
    "out_of_scope",
)
OUTCOMES = {
    "report_ready": {"submitted"},
    "submitted": {"accepted", "rejected", "potential_duplicate"},
    "accepted": {"reward_pending", "reward_received"},
    "reward_pending": {"reward_received"},
}
SECTIONS = {
    "environment": "Research environment",
    "prerequisites": "Documented prerequisites",
    "observations": "Researcher-recorded observations",
    "impact": "Demonstrated security impact",
    "severity_rationale": "Severity rationale",
    "remediation": "Remediation",
    "limitations": "Research limitations",
    "eligibility_basis": "Eligibility rationale",
}
Eligibility = Literal["eligible", "ineligible", "uncertain"]
RewardEligibility = Literal["eligible", "ineligible", "uncertain", "not_assessed"]


class Assessment(StrictModel):
    environment: Text
    prerequisites: Text
    observations: Text
    impact: Text
    severity_rationale: Text
    remediation: Text
    limitations: Text
    eligibility_basis: Text
    classification: Label
    evidence: list[str] = Field(min_length=1, max_length=20)
    report_eligibility: Eligibility
    cve_eligibility: RewardEligibility = "not_assessed"
    points_eligibility: RewardEligibility = "not_assessed"
    reward_eligibility: RewardEligibility = "not_assessed"

    @field_validator("evidence")
    @classmethod
    def distinct(cls, values: list[str]) -> list[str]:
        if len(set(values)) != len(values) or any(
            not re.fullmatch(r"[a-f0-9]{32}", value) for value in values
        ):
            raise ValueError("Supply distinct evidence IDs.")
        return values


class FindingInput(StrictModel):
    title: Label
    summary: Text


def lookup(db: sqlite3.Connection, ref: str) -> sqlite3.Row:
    return required(
        db.execute("SELECT * FROM findings WHERE id=?", (ref,)).fetchone(), "Finding"
    )


def current(
    db: sqlite3.Connection, cfg: Config, ref: str
) -> tuple[sqlite3.Row, sqlite3.Row]:
    case = lookup(db, ref)
    _, grant = artifact(db, cfg, case["artifact"])
    return case, grant


def create(db: sqlite3.Connection, cfg: Config, task: str, data: FindingInput) -> str:
    artifact(db, cfg, task)
    ref = identifier()
    db.execute(
        "INSERT INTO findings VALUES (?,?,?,?,?,?)",
        (ref, task, data.title, "candidate", data.summary, stamp()),
    )
    event(db, "candidate", ref, {})
    return ref


def has_submitted(db: sqlite3.Connection, ref: str) -> bool:
    return (
        db.execute(
            "SELECT 1 FROM events WHERE kind='submission_outcome' AND subject=? LIMIT 1",
            (ref,),
        ).fetchone()
        is not None
    )


def record_review(
    db: sqlite3.Connection,
    key: bytes,
    cfg: Config,
    ref: str,
    status: str,
    reason: str,
    advisory: str | None,
) -> None:
    case = lookup(db, ref)
    if status not in {"out_of_scope", "needs_context"}:
        current(db, cfg, ref)
    else:
        running(db)
    if has_submitted(db, ref):
        raise Error("Updates to submitted work belong in the outcome log.")
    if case["status"] in {"rejected", "reward_received"} or status not in REVIEW_STATES:
        raise Error("That finding transition is unavailable.")
    if status in {"known_issue", "potential_duplicate"} and not advisory:
        raise Error("Record the advisory or documented comparison reference.")
    db.execute("UPDATE findings SET status=? WHERE id=?", (status, ref))
    notes = {"reason": reason, "advisory": advisory}
    event(
        db,
        "review_decision",
        ref,
        {"status": status},
        put_blob(db, key, json.dumps(notes).encode()),
    )


def attach(
    db: sqlite3.Connection, key: bytes, cfg: Config, ref: str, label: str, data: bytes
) -> str:
    case, _ = current(db, cfg, ref)
    if case["status"] not in {
        "candidate",
        "needs_context",
        "awaiting_validation",
        "insufficient_evidence",
    }:
        raise Error("Reopen evidence review before attaching additional evidence.")
    if not data or not 1 <= len(label) <= 180:
        raise Error("Evidence needs a label and nonempty content.")
    evidence = identifier()
    db.execute(
        "INSERT INTO evidence VALUES (?,?,?,?,?)",
        (evidence, ref, label, put_blob(db, key, data), stamp()),
    )
    event(db, "evidence_attached", ref, {"id": evidence})
    return evidence


def evidence_rows(
    db: sqlite3.Connection, key: bytes, ref: str, ids: list[str]
) -> list[dict[str, str]]:
    records = []
    for evidence in ids:
        row = required(
            db.execute(
                """SELECT e.id,e.label,e.blob,b.sha256 FROM evidence e JOIN blobs b ON e.blob=b.id
                   WHERE e.id=? AND e.finding=?""",
                (evidence, ref),
            ).fetchone(),
            "Evidence for this finding",
        )
        blob(db, key, row["blob"])
        records.append({field: row[field] for field in ("id", "label", "sha256")})
    return records


def validate(
    db: sqlite3.Connection,
    key: bytes,
    cfg: Config,
    ref: str,
    details: Assessment,
    confirmed: bool,
) -> int:
    case, grant = current(db, cfg, ref)
    if not confirmed or case["status"] not in {
        "candidate",
        "needs_context",
        "awaiting_validation",
        "insufficient_evidence",
    }:
        raise Error(
            "Explicitly confirm the observed impact from an open evidence-review state."
        )
    evidence_rows(db, key, ref, details.evidence)
    seq = event(
        db,
        "human_validated",
        ref,
        {"rule": grant["rule"], "version": grant["version"]},
        put_blob(db, key, details.model_dump_json().encode()),
    )
    db.execute("UPDATE findings SET status='human_validated' WHERE id=?", (ref,))
    return seq


def latest_validation(db: sqlite3.Connection, ref: str) -> sqlite3.Row | None:
    return db.execute(
        "SELECT * FROM events WHERE subject=? AND kind='human_validated' ORDER BY seq DESC",
        (ref,),
    ).fetchone()


def make_report(db: sqlite3.Connection, key: bytes, cfg: Config, ref: str) -> str:
    case, grant = current(db, cfg, ref)
    if has_submitted(db, ref):
        raise Error("This submission already has a recorded outcome or reference.")
    validation = (
        latest_validation(db, ref)
        if case["status"] in {"human_validated", "report_ready"}
        else None
    )
    if validation and json.loads(validation["detail"])["rule"] != grant["rule"]:
        validation = None
    details = (
        Assessment.model_validate_json(blob(db, key, validation["blob"]))
        if validation
        else None
    )
    snapshot = {
        "title": case["title"],
        "identifier": grant["identifier"],
        "version": grant["version"],
        "summary": case["summary"],
        "rule": grant["rule"],
        "assessment": details.model_dump() if details else None,
        "references": evidence_rows(db, key, ref, details.evidence) if details else [],
    }
    revision = db.execute(
        "SELECT COALESCE(MAX(revision),0)+1 FROM reports WHERE finding=?", (ref,)
    ).fetchone()[0]
    doc = identifier()
    db.execute(
        "INSERT INTO reports VALUES (?,?,?,?,?,?,NULL)",
        (
            doc,
            ref,
            revision,
            grant["rule"],
            validation["seq"] if validation else None,
            put_blob(db, key, json.dumps(snapshot).encode()),
        ),
    )
    event(db, "report_drafted", ref, {"report": doc, "revision": revision})
    return doc


def approve_report(
    db: sqlite3.Connection, key: bytes, cfg: Config, report: str, confirmed: bool
) -> None:
    row = required(
        db.execute("SELECT * FROM reports WHERE id=?", (report,)).fetchone(), "Report"
    )
    case, grant = current(db, cfg, row["finding"])
    validation = latest_validation(db, case["id"])
    latest = db.execute(
        "SELECT id FROM reports WHERE finding=? ORDER BY revision DESC LIMIT 1",
        (case["id"],),
    ).fetchone()[0]
    if (
        not confirmed
        or row["id"] != latest
        or case["status"] not in {"human_validated", "report_ready"}
        or not validation
        or row["validation"] != validation["seq"]
        or row["rule"] != grant["rule"]
    ):
        raise Error(
            "Approve the latest draft after current human validation and authorization."
        )
    data = json.loads(blob(db, key, row["blob"]))
    details = Assessment.model_validate(data["assessment"])
    if details.report_eligibility != "eligible":
        raise Error("A documented eligible reporting decision is required.")
    evidence_rows(db, key, case["id"], details.evidence)
    db.execute("UPDATE reports SET approved=? WHERE id=?", (stamp(), report))
    db.execute("UPDATE findings SET status='report_ready' WHERE id=?", (case["id"],))
    event(db, "report_approved", case["id"], {"report": report})


def report_bytes(
    db: sqlite3.Connection,
    key: bytes,
    cfg: Config,
    report: str,
    final: bool,
    json_format: bool,
) -> bytes:
    row = required(
        db.execute("SELECT * FROM reports WHERE id=?", (report,)).fetchone(), "Report"
    )
    if final:
        case, grant = current(db, cfg, row["finding"])
        validation = latest_validation(db, case["id"])
        latest = db.execute(
            "SELECT id FROM reports WHERE finding=? ORDER BY revision DESC LIMIT 1",
            (case["id"],),
        ).fetchone()[0]
        if (
            not row["approved"]
            or report != latest
            or row["rule"] != grant["rule"]
            or case["status"]
            not in {
                "report_ready",
                "submitted",
                "accepted",
                "rejected",
                "reward_pending",
                "reward_received",
            }
            or not validation
            or row["validation"] != validation["seq"]
        ):
            raise Error(
                "Current validation, authorization and explicit approval are required for final export."
            )
    data = json.loads(blob(db, key, row["blob"]))
    data.update(
        {"status": "approved" if final else "draft", "revision": row["revision"]}
    )
    if json_format:
        return (json.dumps(data, indent=2) + "\n").encode()
    details = data["assessment"] or {}
    fields: dict[str, str] = {
        "Title": data["title"],
        "Affected software": data["identifier"],
        "Exact affected version": data["version"],
        "Executive summary": data["summary"],
        "Classification": details.get("classification", "Pending"),
    }
    fields.update(
        {
            heading: details.get(key, "Pending researcher input.")
            for key, heading in SECTIONS.items()
        }
    )
    fields["Evidence references"] = (
        "\n".join(
            f"{entry['id']} · {entry['label']} · SHA-256 {entry['sha256']}"
            for entry in data["references"]
        )
        or "Pending."
    )
    fields["Eligibility assessment"] = (
        "\n".join(
            f"{label.replace('_', ' ').capitalize()} — {details.get(label, 'not assessed')}"
            for label in (
                "report_eligibility",
                "cve_eligibility",
                "points_eligibility",
                "reward_eligibility",
            )
        )
        + f"\nRule snapshot — {data['rule']}"
    )
    headline = (
        "# Approved disclosure" if final else "# DRAFT · Researcher review required"
    )
    body = [
        f"## {field}\n\n"
        + "\n".join(f"> {html.escape(line)}" for line in value.splitlines())
        for field, value in fields.items()
    ]
    return (headline + "\n\n" + "\n\n".join(body) + "\n").encode()


def outcome(
    db: sqlite3.Connection,
    key: bytes,
    cfg: Config,
    ref: str,
    status: str,
    reference: str,
    amount: int | None,
    currency: str | None,
) -> None:
    case = lookup(db, ref)
    if status not in OUTCOMES.get(case["status"], set()):
        raise Error("Outcome is incompatible with the current finding status.")
    if status == "submitted":
        latest = required(
            db.execute(
                "SELECT id FROM reports WHERE finding=? ORDER BY revision DESC LIMIT 1",
                (ref,),
            ).fetchone(),
            "Report",
        )
        report_bytes(db, key, cfg, latest["id"], True, False)
    if status == "reward_received":
        if (
            amount is None
            or amount <= 0
            or not currency
            or not re.fullmatch(r"[A-Z]{3}", currency)
        ):
            raise Error(
                "Supply the received payment in minor units and a three-letter currency code."
            )
    elif amount is not None or currency is not None:
        raise Error("Amount and currency are recorded only for received rewards.")
    db.execute("UPDATE findings SET status=? WHERE id=?", (status, ref))
    event(
        db,
        "submission_outcome",
        ref,
        {"status": status, "amount_minor": amount, "currency": currency},
        put_blob(db, key, reference.encode()),
    )
