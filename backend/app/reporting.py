from html import escape
from io import BytesIO
from pathlib import Path
from typing import cast

from reportlab.lib.styles import ParagraphStyle, getSampleStyleSheet
from reportlab.lib.units import inch
from reportlab.pdfbase import pdfmetrics
from reportlab.pdfbase.ttfonts import TTFont
from reportlab.platypus import Flowable, Paragraph, SimpleDocTemplate, Spacer
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.models import Asset, Evidence, Finding, Program, Report, Review, Rule
from app.schemas import ReportInput

REVIEW_LABELS = {
    "validation_approved": "Researcher-supplied validation record",
    "independent_verification": "Independent verification",
    "false_positive_review": "False-positive review",
    "duplicate_review": "Duplicate assessment",
    "severity_assessment": "Preliminary severity",
    "eligibility_review": "Eligibility review",
}


def snapshot(
    db: Session,
    finding: Finding,
    asset: Asset,
    program: Program,
    rule: Rule,
    data: ReportInput,
) -> dict[str, str]:
    result = {
        "Title": finding.title,
        "Executive summary": finding.summary,
        "Affected component": asset.name,
        "Component identifier": asset.identifier,
        "Affected version": asset.version,
        "Classification": finding.category,
        "Research environment": data.environment,
    }
    evidence = db.scalars(
        select(Evidence)
        .where(Evidence.finding_id == finding.id)
        .order_by(Evidence.created_at)
    ).all()
    result["Supporting evidence"] = "\n".join(
        f"{item.name} | {item.id} | SHA-256 {item.sha256}" for item in evidence
    )
    for stage, label in REVIEW_LABELS.items():
        review = db.scalar(
            select(Review)
            .where(
                Review.finding_id == finding.id,
                Review.stage == stage,
                Review.decision.notin_(("hold", "cancel")),
            )
            .order_by(Review.created_at.desc())
            .limit(1)
        )
        if review:
            details = "\n".join(
                f"{key.replace('_', ' ').capitalize()} — {value}"
                for key, value in review.details.items()
            )
            references = ", ".join(review.evidence_ids)
            result[label] = "\n".join(
                filter(
                    None,
                    (
                        review.decision.replace("_", " ").capitalize(),
                        review.rationale,
                        details,
                        f"Evidence references — {references}" if references else "",
                    ),
                )
            )
            if stage == "severity_assessment" and "prerequisites" in review.details:
                result["Required prerequisites"] = review.details["prerequisites"]
    result["Remediation"] = data.remediation
    result["Research limitations"] = data.limitations
    result["Disclosure notes"] = data.disclosure
    result["Program reporting requirements"] = (
        f"{program.name} · Rules {rule.version}\n{rule.reporting_requirements}"
    )
    return result


def render(report: Report, output_format: str) -> tuple[bytes, str]:
    title = f"{'Approved' if report.approved_at else 'Draft'} disclosure report · Revision {report.revision}"
    if output_format == "md":
        fields = "\n\n".join(
            f"## {heading}\n\n{quote(text)}"
            for heading, text in report.snapshot.items()
        )
        return f"# {title}\n\n{fields}\n".encode(), "text/markdown"
    if output_format == "html":
        fields = "".join(
            f"<section><h2>{escape(heading)}</h2><pre>{escape(text)}</pre></section>"
            for heading, text in report.snapshot.items()
        )
        html = f'<!doctype html><html lang="en"><meta charset="utf-8"><title>{escape(title)}</title><h1>{escape(title)}</h1>{fields}</html>'
        return html.encode(), "text/html"
    stream = BytesIO()
    styles = getSampleStyleSheet()
    font = Path("/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf")
    if font.exists():
        pdfmetrics.registerFont(TTFont("DejaVuReport", str(font)))
        for name in ("Title", "Heading2", "BodyText"):
            cast(ParagraphStyle, styles[name]).fontName = "DejaVuReport"
    elements: list[Flowable] = [Paragraph(escape(title), styles["Title"])]
    for heading, text in report.snapshot.items():
        elements.append(Paragraph(escape(heading), styles["Heading2"]))
        for line in text.splitlines():
            elements.append(Paragraph(escape(line), styles["BodyText"]))
        elements.append(Spacer(1, 0.14 * inch))
    SimpleDocTemplate(stream, title=title).build(elements)
    return stream.getvalue(), "application/pdf"


def quote(value: str) -> str:
    return "\n".join(f"> {escape(line)}" for line in value.splitlines())
