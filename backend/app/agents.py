import json
from datetime import timedelta
from math import ceil

import httpx
from pydantic import ValidationError
from sqlalchemy import select
from sqlalchemy.orm import Session
from sqlalchemy.orm.session import sessionmaker

from app.config import Settings
from app.database import begin_write
from app.models import Agent, AgentRun, Asset, Evidence, Finding, Job, Review, User, now
from app.schemas import AgentOutput
from app.workflow import audit, fail, get, job_scope, lock_control, notify, record

ROLES = {
    "software": (
        "Software Intake",
        "WordPress Review",
        "npm Review",
        "Dependency Review",
        "Code Review",
        "Local Environment Review",
        "Software Documentation",
    ),
    "web": (
        "Application Intake",
        "Application Review",
        "API Review",
        "Authentication Review",
        "Business Logic Review",
        "Browser Security Review",
        "Web Documentation",
    ),
    "shared": (
        "Program Rules",
        "Scope Review",
        "Eligibility",
        "Evidence Review",
        "Independent Verification",
        "False-Positive Review",
        "Duplicate Review",
        "Severity Assessment",
        "Report Writing",
        "Report Quality",
        "Research Memory",
    ),
}
STAGE_ROLES = {
    "software_intake": ("candidate",),
    "application_intake": ("candidate",),
    "wordpress_review": ("evidence_review",),
    "npm_review": ("evidence_review",),
    "dependency_review": ("evidence_review",),
    "code_review": ("evidence_review",),
    "application_review": ("evidence_review",),
    "api_review": ("evidence_review",),
    "authentication_review": ("evidence_review",),
    "business_logic_review": ("evidence_review",),
    "browser_security_review": ("evidence_review",),
    "local_environment_review": ("validation_pending",),
    "software_documentation": ("report_draft",),
    "web_documentation": ("report_draft",),
    "program_rules": ("candidate", "eligibility_review"),
    "scope_review": ("candidate", "eligibility_review"),
    "eligibility": ("eligibility_review",),
    "evidence_review": ("evidence_review",),
    "independent_verification": ("independent_verification",),
    "false_positive_review": ("false_positive_review",),
    "duplicate_review": ("duplicate_review",),
    "severity_assessment": ("severity_assessment",),
    "report_writing": ("report_draft",),
    "report_quality": ("report_quality_review",),
    "research_memory": ("closed", "rejected", "duplicate"),
}
DECISIONS = [
    "ready_for_human_review",
    "missing_evidence",
    "missing_review",
    "insufficient_information",
]
MAX_INPUT = 2048
MAX_OUTPUT = 128


def current_agents(db: Session) -> list[Agent]:
    agents = db.scalars(
        select(Agent).order_by(Agent.engine, Agent.name, Agent.version.desc())
    ).all()
    seen: dict[str, Agent] = {}
    for agent in agents:
        seen.setdefault(agent.slug, agent)
    return list(seen.values())


def seed_agents(db: Session, config: Settings) -> None:
    existing = {item.slug for item in current_agents(db)}
    for engine, names in ROLES.items():
        for name in names:
            slug = name.lower().replace("-", "_").replace(" ", "_")
            if slug not in existing:
                db.add(
                    Agent(
                        slug=slug,
                        version=1,
                        name=name,
                        engine=engine,
                        enabled=True,
                        model=config.ai_model or "unconfigured",
                        budget_micros=0,
                        timeout_seconds=10,
                    )
                )


def price(input_tokens: int, output_tokens: int, config: Settings) -> int:
    return ceil(
        (input_tokens * config.ai_input_price + output_tokens * config.ai_output_price)
        / 1_000_000
    )


def call_provider(
    config: Settings, agent: Agent, metadata: dict[str, str | int]
) -> tuple[AgentOutput, int, int]:
    instruction = (
        f"Checklist stage {agent.slug}, revision {agent.version}. Assess administrative readiness for human review "
        "using only stage and record counts. Return one JSON object with a decision from "
        f"{', '.join(DECISIONS)}. Use insufficient_information when counts cannot support a decision."
    )
    content = json.dumps(metadata)
    with httpx.Client(
        timeout=httpx.Timeout(agent.timeout_seconds), follow_redirects=False
    ) as client:
        if config.ai_provider == "openai":
            response = client.post(
                "https://api.openai.com/v1/chat/completions",
                headers={
                    "Authorization": f"Bearer {config.ai_key}",
                },
                json={
                    "model": agent.model,
                    "max_completion_tokens": MAX_OUTPUT,
                    "response_format": {"type": "json_object"},
                    "messages": [
                        {"role": "system", "content": instruction},
                        {"role": "user", "content": content},
                    ],
                },
            )
            response.raise_for_status()
            data = response.json()
            return (
                AgentOutput.model_validate_json(
                    data["choices"][0]["message"]["content"]
                ),
                data["usage"]["prompt_tokens"],
                data["usage"]["completion_tokens"],
            )
        response = client.post(
            "https://api.anthropic.com/v1/messages",
            headers={
                "x-api-key": config.ai_key,
                "anthropic-version": "2023-06-01",
            },
            json={
                "model": agent.model,
                "max_tokens": MAX_OUTPUT,
                "system": instruction,
                "messages": [{"role": "user", "content": content}],
            },
        )
        response.raise_for_status()
        data = response.json()
        return (
            AgentOutput.model_validate_json(data["content"][0]["text"]),
            data["usage"]["input_tokens"],
            data["usage"]["output_tokens"],
        )


def run_checklist(
    factory: sessionmaker[Session],
    user_id: str,
    agent_id: str,
    finding_id: str,
    config: Settings,
) -> str:
    if (
        config.demo
        or config.ai_provider not in {"openai", "anthropic"}
        or not config.ai_key
    ):
        raise fail(503, "Model provider is unconfigured")
    with factory.begin() as db:
        begin_write(db)
        lock_control(db)
        user = get(db, User, user_id)
        agent = get(db, Agent, agent_id)
        if (
            not agent.enabled
            or agent.model != config.ai_model
            or agent.id not in {item.id for item in current_agents(db)}
        ):
            raise fail(
                409,
                "Enable the current agent revision and configure the approved model",
            )
        finding = get(db, Finding, finding_id)
        job = get(db, Job, finding.job_id)
        asset, _ = job_scope(db, job, config)
        if (
            agent.engine not in {"shared", asset.engine}
            or finding.status not in STAGE_ROLES[agent.slug]
        ):
            raise fail(403, "Agent is unavailable for this case and stage")
        current = now()
        day = current.replace(hour=0, minute=0, second=0, microsecond=0)
        month = day.replace(day=1)
        reserve = price(MAX_INPUT, MAX_OUTPUT, config)
        if reserve <= 0:
            raise fail(
                503, "Configure positive provider pricing before enabling requests"
            )
        related = db.execute(
            select(AgentRun, Agent.slug, Finding.job_id, Asset.engine)
            .join(Agent, Agent.id == AgentRun.agent_id)
            .join(Finding, Finding.id == AgentRun.finding_id)
            .join(Job, Job.id == Finding.job_id)
            .join(Asset, Asset.id == Job.asset_id)
            .where(AgentRun.created_at >= month)
        ).all()
        monthly = daily = job_total = engine_total = agent_total = requests = tokens = 0
        for run, slug, job_id, engine in related:
            spend = (
                run.estimated_micros
                if run.estimated_micros is not None
                else run.reserved_micros
            )
            monthly += spend
            if run.created_at < day:
                continue
            daily += spend
            requests += 1
            tokens += (
                (run.input_tokens + run.output_tokens)
                if run.input_tokens is not None and run.output_tokens is not None
                else MAX_INPUT + MAX_OUTPUT
            )
            if job_id == job.id:
                job_total += spend
            if engine == asset.engine:
                engine_total += spend
            if slug == agent.slug:
                agent_total += spend
        budgets = (
            (monthly, config.ai_monthly_micros),
            (daily, config.ai_daily_micros),
            (job_total, config.ai_job_micros),
            (engine_total, config.ai_engine_micros),
            (agent_total, agent.budget_micros),
        )
        if (
            any(used + reserve > limit for used, limit in budgets)
            or requests >= config.ai_requests_per_day
            or tokens + MAX_INPUT + MAX_OUTPUT > config.ai_tokens_per_day
        ):
            raise fail(409, "Model budget exhausted")
        evidence = db.scalars(
            select(Evidence.id).where(Evidence.finding_id == finding.id)
        ).all()
        reviews = db.scalars(
            select(Review.id).where(Review.finding_id == finding.id)
        ).all()
        metadata = {
            "stage": finding.status,
            "evidence_count": len(evidence),
            "review_count": len(reviews),
        }
        run = record(
            db,
            AgentRun(
                agent_id=agent.id,
                finding_id=finding.id,
                actor_id=user.id,
                status="reserved",
                provider=config.ai_provider,
                reserved_micros=reserve,
            ),
        )
        run_id = run.id
        audit(db, user, "agent.reserved", run_id, agent=agent.slug)
        if any(5 * (used + reserve) >= 4 * limit for used, limit in budgets):
            notify(db, config, f"budget:{day.date().isoformat()}", "budget_warning")

    outcome = None
    try:
        outcome = call_provider(config, agent, metadata)
        if any(type(count) is not int or count < 0 for count in outcome[1:]):
            outcome = None
    except (
        httpx.HTTPError,
        ValueError,
        KeyError,
        IndexError,
        TypeError,
        ValidationError,
    ):
        pass
    with factory.begin() as db:
        begin_write(db)
        control = lock_control(db, require_running=False)
        run = get(db, AgentRun, run_id)
        if outcome is None:
            run.status = "failed"
            notify(db, config, run.id, "agent_failed")
        else:
            result, input_tokens, output_tokens = outcome
            run.status = "discarded" if control.stopped else "completed"
            run.input_tokens = input_tokens
            run.output_tokens = output_tokens
            run.estimated_micros = price(input_tokens, output_tokens, config)
            if not control.stopped:
                run.result = result.model_dump()
        audit(db, get(db, User, user_id), f"agent.{run.status}", run.id)
    return run_id


def expire_agent_reservations(db: Session) -> None:
    cutoff = now() - timedelta(minutes=10)
    for run in db.scalars(
        select(AgentRun).where(
            AgentRun.status == "reserved", AgentRun.created_at < cutoff
        )
    ):
        run.status = "unconfirmed"
        audit(db, None, "agent.unconfirmed", run.id)
