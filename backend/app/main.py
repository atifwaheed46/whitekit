import hashlib
import os
import secrets
from datetime import timedelta
from pathlib import Path
from typing import Annotated, Literal, TypeAlias

from cryptography.exceptions import InvalidTag
from cryptography.hazmat.primitives.ciphers.aead import AESGCM
from fastapi import (
    Depends,
    FastAPI,
    File,
    Form,
    HTTPException,
    Query,
    Request,
    Response,
    UploadFile,
)
from fastapi.exceptions import RequestValidationError
from fastapi.responses import FileResponse, JSONResponse
from fastapi.staticfiles import StaticFiles
from sqlalchemy import func, select, text
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session, sessionmaker
from starlette.types import ASGIApp, Receive, Scope, Send

from app import agents, reporting, security
from app.config import DEMO_EMAIL, Settings
from app.database import begin_write, connect
from app.models import (
    Agent,
    AgentRun,
    Asset,
    Audit,
    Authorization,
    Base,
    Control,
    Evidence,
    EvidenceBlob,
    Finding,
    Job,
    Memory,
    Notification,
    Payment,
    Program,
    Report,
    Review,
    Rule,
    Session as LoginSession,
    Submission,
    SubmissionEvent,
    User,
    now,
)
from app.presentation import finding_view, grouped, view, workflow_metrics
from app.schemas import (
    AgentInput,
    AgentRequest,
    AuthorizationInput,
    FindingInput,
    JobAction,
    JobAuthorization,
    JobInput,
    Login,
    MemoryInput,
    PaymentInput,
    ProgramInput,
    ReportInput,
    ReviewInput,
    RuleInput,
    SoftwareInput,
    StopInput,
    SubmissionInput,
    SubmissionUpdate,
    WebInput,
)
from app.workflow import (
    SOFTWARE_CATEGORIES,
    WEB_CATEGORIES,
    WRITABLE_EVIDENCE,
    act_on_job,
    audit,
    check_authorization,
    check_rule,
    create_job,
    fail,
    get,
    job_scope,
    latest_report,
    lock_control,
    notify,
    options,
    record,
    rule_status,
    safe_filename,
    source_url,
    stop_invalid_jobs,
    stop_jobs,
    transition,
    utc_naive,
    web_origin,
)

SUBMISSION_FLOW = {
    "submitted": {
        "awaiting_triage",
        "under_review",
        "accepted",
        "rejected",
        "duplicate",
    },
    "awaiting_triage": {
        "under_review",
        "needs_more_information",
        "accepted",
        "rejected",
        "duplicate",
    },
    "under_review": {"needs_more_information", "accepted", "rejected", "duplicate"},
    "needs_more_information": {"under_review", "accepted", "rejected", "duplicate"},
    "accepted": {"resolved", "cve_assigned", "reward_pending", "reward_paid", "closed"},
    "resolved": {"cve_assigned", "reward_pending", "reward_paid", "closed"},
    "cve_assigned": {"resolved", "reward_pending", "reward_paid", "closed"},
    "reward_pending": {"reward_paid", "closed"},
    "reward_paid": {"closed"},
    "rejected": {"closed"},
    "duplicate": {"closed"},
    "closed": set(),
}
COLLECTIONS: dict[str, type[Base]] = {
    "programs": Program,
    "rules": Rule,
    "assets": Asset,
    "authorizations": Authorization,
    "jobs": Job,
    "evidence": Evidence,
    "reviews": Review,
    "reports": Report,
    "submissions": Submission,
    "payments": Payment,
    "memory": Memory,
    "audit": Audit,
    "notifications": Notification,
    "agent-runs": AgentRun,
}


class BodyLimit:
    def __init__(self, app: ASGIApp, limit: int):
        self.app = app
        self.limit = limit

    async def __call__(self, scope: Scope, receive: Receive, send: Send):
        if scope["type"] != "http" or scope["method"] in {"GET", "HEAD", "OPTIONS"}:
            await self.app(scope, receive, send)
            return
        size = 0

        async def bounded():
            nonlocal size
            message = await receive()
            size += len(message.get("body", b""))
            if size > self.limit:
                raise fail(413, "Request body is too large")
            return message

        await self.app(scope, bounded, send)


def database(request: Request):
    factory: sessionmaker[Session] = request.app.state.session_factory
    with factory.begin() as db:
        if request.method not in {"GET", "HEAD"}:
            begin_write(db)
        yield db


Db: TypeAlias = Annotated[Session, Depends(database, scope="function")]


def identity(db: Session, request: Request) -> tuple[User, LoginSession]:
    token = request.cookies.get("research_session", "")
    session = (
        db.scalar(
            select(LoginSession).where(
                LoginSession.token_hash == security.digest(token),
                LoginSession.expires_at > now(),
            )
        )
        if token
        else None
    )
    user = db.get(User, session.user_id) if session else None
    if user is None or session is None:
        raise fail(401, "Sign in to continue")
    if request.method not in {"GET", "HEAD"} and not secrets.compare_digest(
        session.csrf, request.headers.get("X-CSRF-Token", "")
    ):
        raise fail(403, "Request verification failed")
    return user, session


def current(request: Request, db: Db) -> User:
    return identity(db, request)[0]


Actor: TypeAlias = Annotated[User, Depends(current)]


def admin(user: Actor) -> User:
    if user.role != "admin":
        raise fail(403, "Administrator access is required")
    return user


Admin: TypeAlias = Annotated[User, Depends(admin)]


def create_app(config: Settings | None = None) -> FastAPI:
    config = config or Settings.from_env()
    app = FastAPI(
        title="Whitekit API",
        version="0.1.0",
        docs_url=None,
        redoc_url=None,
        openapi_url=None,
    )
    app.add_middleware(BodyLimit, limit=config.evidence_max_bytes + 65_536)
    factory = sessionmaker(connect(config.database_url), expire_on_commit=False)
    app.state.session_factory = factory
    cipher = AESGCM(config.evidence_key)
    default_password = security.PASSWORDS.hash(secrets.token_urlsafe(32))
    rate = security.RateLimit(300, 60)
    login_rate = security.RateLimit(8, 300)

    @app.middleware("http")
    async def headers(request: Request, call_next):
        ip = request.client.host if request.client else "unknown"
        if request.url.path.startswith("/api") and rate.blocked(ip):
            response = JSONResponse({"detail": "Too many requests"}, status_code=429)
        else:
            response = await call_next(request)
        response.headers.update(
            {
                "X-Content-Type-Options": "nosniff",
                "X-Frame-Options": "DENY",
                "Referrer-Policy": "no-referrer",
                "Permissions-Policy": "camera=(), microphone=(), geolocation=()",
                "Content-Security-Policy": "default-src 'self'; object-src 'none'; frame-ancestors 'none'; base-uri 'none'; form-action 'self'",
            }
        )
        if request.url.path.startswith("/api"):
            response.headers["Cache-Control"] = "no-store"
        return response

    @app.exception_handler(RequestValidationError)
    async def invalid_request(_request: Request, error: RequestValidationError):
        return JSONResponse(
            status_code=422,
            content={
                "detail": [
                    {
                        "field": ".".join(str(part) for part in item["loc"]),
                        "message": item["msg"],
                    }
                    for item in error.errors()
                ]
            },
        )

    @app.exception_handler(IntegrityError)
    async def duplicate(_request: Request, _error: IntegrityError):
        return JSONResponse(
            status_code=409, content={"detail": "A conflicting record already exists"}
        )

    def start_session(db: Session, user: User, response: Response):
        token, csrf = security.create_session(db, user)
        response.set_cookie(
            "research_session",
            token,
            httponly=True,
            secure=config.secure_cookie,
            samesite="strict",
            max_age=28800,
            path="/",
        )
        audit(db, user, "session.started", user.id)
        return {
            "email": user.email,
            "role": user.role,
            "csrf": csrf,
            "demo": config.demo,
        }

    @app.get("/healthz")
    def health(db: Db):
        db.execute(text("SELECT 1"))
        if db.get(Control, 1) is None:
            raise fail(503, "Database migrations are required")
        return {"status": "ok"}

    @app.get("/api/config")
    def public_config():
        return {"demo": config.demo}

    @app.post("/api/session")
    def login(data: Login, request: Request, response: Response, db: Db):
        address = request.client.host if request.client else "unknown"
        if login_rate.blocked(address):
            raise fail(429, "Too many sign-in attempts")
        user = security.authenticate(db, data.email, data.password, default_password)
        if user is None:
            raise fail(401, "Invalid email or password")
        return start_session(db, user, response)

    @app.post("/api/demo-session")
    def demo_login(response: Response, db: Db):
        if not config.demo:
            raise fail(404, "Demo access is unavailable")
        user = db.scalar(select(User).where(User.email == DEMO_EMAIL))
        if user is None:
            # Keep demo workspaces seeded before the rename accessible.
            user = db.scalar(
                select(User).where(User.email == "demo@research-console.test")
            )
        if user is None:
            raise fail(503, "Demo records have not been seeded")
        return start_session(db, user, response)

    @app.get("/api/session")
    def session_view(request: Request, db: Db):
        user, session = identity(db, request)
        return {
            "email": user.email,
            "role": user.role,
            "csrf": session.csrf,
            "demo": config.demo,
        }

    @app.delete("/api/session", status_code=204)
    def logout(request: Request, response: Response, db: Db):
        user, session = identity(db, request)
        db.delete(session)
        response.delete_cookie(
            "research_session",
            path="/",
            secure=config.secure_cookie,
            httponly=True,
            samesite="strict",
        )
        audit(db, user, "session.ended", user.id)

    @app.get("/api/catalog")
    def catalog(_user: Actor):
        return {"software": SOFTWARE_CATEGORIES, "web": WEB_CATEGORIES}

    @app.get("/api/overview")
    def overview(db: Db, _user: Actor):
        jobs = grouped(db, Job.status)
        findings = grouped(db, Finding.status)
        submissions = grouped(db, Submission.status)
        earnings = dict(
            db.execute(
                select(Payment.currency, func.sum(Payment.amount_minor)).group_by(
                    Payment.currency
                )
            )
            .tuples()
            .all()
        )
        engine_counts = dict(
            db.execute(
                select(Asset.engine, func.count(Job.id))
                .select_from(Asset)
                .outerjoin(Job, Job.asset_id == Asset.id)
                .group_by(Asset.engine)
            )
            .tuples()
            .all()
        )
        statuses = {
            "findings": findings,
            "jobs": jobs,
            "submissions": submissions,
            "engine_counts": engine_counts,
            "earnings_minor": earnings,
        }
        activity = []
        for offset in range(6, -1, -1):
            day = (now() - timedelta(days=offset)).replace(
                hour=0, minute=0, second=0, microsecond=0
            )
            tomorrow = day + timedelta(days=1)
            found = db.scalar(
                select(func.count())
                .select_from(Finding)
                .where(Finding.created_at >= day, Finding.created_at < tomorrow)
            )
            reviewed = db.scalar(
                select(func.count())
                .select_from(Review)
                .where(Review.created_at >= day, Review.created_at < tomorrow)
            )
            activity.append(
                {"day": day.strftime("%a"), "findings": found, "reviews": reviewed}
            )
        spending = db.execute(
            select(
                func.coalesce(func.sum(AgentRun.estimated_micros), 0),
                func.coalesce(func.sum(AgentRun.input_tokens), 0),
                func.coalesce(func.sum(AgentRun.output_tokens), 0),
                func.count(AgentRun.id),
            )
        ).one()
        today = now().replace(hour=0, minute=0, second=0, microsecond=0)
        charged = func.coalesce(AgentRun.estimated_micros, AgentRun.reserved_micros)
        today_micros = (
            db.scalar(select(func.sum(charged)).where(AgentRun.created_at >= today))
            or 0
        )
        month_micros = (
            db.scalar(
                select(func.sum(charged)).where(
                    AgentRun.created_at >= today.replace(day=1)
                )
            )
            or 0
        )
        return {
            **statuses,
            "activity": activity,
            "metrics": workflow_metrics(db, spending[0]),
            "stopped": get(db, Control, 1).stopped,
            "demo": config.demo,
            "agent_count": len(agents.current_agents(db)),
            "latest_findings": [
                finding_view(db, item)
                for item in db.scalars(
                    select(Finding).order_by(Finding.updated_at.desc()).limit(5)
                )
            ],
            "recent_events": [
                view(item)
                for item in db.scalars(
                    select(Audit)
                    .where(Audit.action.notin_(("session.started", "session.ended")))
                    .order_by(Audit.created_at.desc())
                    .limit(6)
                )
            ],
            "usage": {
                "estimated_micros": spending[0],
                "input_tokens": spending[1],
                "output_tokens": spending[2],
                "requests": spending[3],
                "daily_budget_micros": config.ai_daily_micros,
                "monthly_budget_micros": config.ai_monthly_micros,
                "daily_charged_micros": today_micros,
                "monthly_charged_micros": month_micros,
            },
        }

    @app.post("/api/programs", status_code=201)
    def create_program(data: ProgramInput, db: Db, actor: Admin):
        lock_control(db, require_running=False)
        item = record(db, Program(name=data.name, url=source_url(str(data.url))))
        audit(db, actor, "program.created", item.id)
        return view(item)

    @app.post("/api/programs/{program_id}/rules", status_code=201)
    def create_rule(program_id: str, data: RuleInput, db: Db, actor: Admin):
        lock_control(db, require_running=False)
        get(db, Program, program_id)
        item = record(
            db,
            Rule(
                program_id=program_id,
                source_url=source_url(str(data.source_url)),
                verified_at=now() if data.verified else None,
                verified_by=actor.id if data.verified else None,
                **data.model_dump(exclude={"source_url", "verified"}),
            ),
        )
        audit(db, actor, "rules.recorded", item.id, verified=str(data.verified))
        return view(item)

    @app.post("/api/engines/software/assets", status_code=201)
    def software_intake(data: SoftwareInput, db: Db, actor: Actor):
        lock_control(db)
        get(db, Program, data.program_id)
        asset = record(db, Asset(engine="software", **data.model_dump()))
        audit(db, actor, "asset.software_registered", asset.id)
        return view(asset)

    @app.post("/api/engines/web/assets", status_code=201)
    def web_intake(data: WebInput, db: Db, actor: Actor):
        lock_control(db)
        get(db, Program, data.program_id)
        asset = record(
            db,
            Asset(
                engine="web",
                identifier=web_origin(data),
                **data.model_dump(exclude={"origin"}),
            ),
        )
        audit(db, actor, "asset.web_registered", asset.id)
        return view(asset)

    @app.post("/api/authorizations", status_code=201)
    def grant(data: AuthorizationInput, db: Db, actor: Admin):
        lock_control(db, require_running=False)
        ends = utc_naive(data.expires_at)
        if ends <= now():
            raise fail(422, "Set an expiration in the future")
        asset, rule = get(db, Asset, data.asset_id), get(db, Rule, data.rule_id)
        check_rule(db, asset, rule, config)
        item = record(
            db,
            Authorization(
                asset_id=asset.id,
                rule_id=rule.id,
                basis=data.basis,
                expires_at=ends,
                approved_by=actor.id,
            ),
        )
        audit(db, actor, "authorization.granted", item.id)
        return view(item)

    @app.post("/api/authorizations/{identifier}/revoke")
    def revoke(identifier: str, db: Db, actor: Admin):
        lock_control(db, require_running=False)
        item = get(db, Authorization, identifier)
        if item.revoked_at is None:
            item.revoked_at = now()
            audit(db, actor, "authorization.revoked", item.id)
            stop_invalid_jobs(db, item.id, actor)
        return view(item)

    @app.post("/api/jobs", status_code=201)
    def new_job(data: JobInput, db: Db, actor: Actor):
        return view(create_job(db, actor, data, config))

    @app.post("/api/jobs/{identifier}/actions")
    def job_action(identifier: str, data: JobAction, db: Db, actor: Actor):
        lock_control(db, require_running=data.action not in {"pause", "cancel"})
        job = get(db, Job, identifier)
        act_on_job(db, actor, job, data, config)
        return view(job)

    @app.put("/api/jobs/{identifier}/authorization")
    def renew_job_authorization(
        identifier: str, data: JobAuthorization, db: Db, actor: Admin
    ):
        lock_control(db, require_running=False)
        job = get(db, Job, identifier)
        asset = get(db, Asset, job.asset_id)
        rule = check_authorization(db, asset, data.authorization_id, config)
        previous = get(db, Authorization, job.authorization_id)
        if previous.id == data.authorization_id:
            return view(job)
        job.authorization_id = data.authorization_id
        audit(
            db,
            actor,
            "job.authorization_renewed",
            job.id,
            previous=previous.id,
            current=data.authorization_id,
        )
        if rule.id != previous.rule_id:
            stages = {
                "report_draft",
                "report_quality_review",
                "awaiting_human_approval",
                "approved_for_manual_submission",
            }
            for case in db.scalars(select(Finding).where(Finding.job_id == job.id)):
                if case.status in stages:
                    case.status = "eligibility_review"
                elif case.status == "on_hold" and case.resume_status in stages:
                    case.resume_status = "eligibility_review"
                else:
                    continue
                case.updated_at = now()
                audit(
                    db, actor, "finding.eligibility_reopened", case.id, rule_id=rule.id
                )
        return view(job)

    @app.get("/api/findings")
    def list_findings(
        db: Db,
        _actor: Actor,
        offset: int = Query(0, ge=0),
        limit: int = Query(100, ge=1, le=200),
    ):
        return [
            finding_view(db, item)
            for item in db.scalars(
                select(Finding)
                .order_by(Finding.updated_at.desc())
                .offset(offset)
                .limit(limit)
            )
        ]

    @app.post("/api/findings", status_code=201)
    def new_finding(data: FindingInput, db: Db, actor: Actor):
        lock_control(db)
        job = get(db, Job, data.job_id)
        if job.status != "running" or job.deadline <= now():
            raise fail(409, "A running review job is required")
        asset, _ = job_scope(db, job, config)
        if data.category not in (
            SOFTWARE_CATEGORIES if asset.engine == "software" else WEB_CATEGORIES
        ):
            raise fail(
                422, "This category is unavailable for the selected intake engine"
            )
        finding = record(
            db, Finding(created_by=actor.id, status="candidate", **data.model_dump())
        )
        audit(db, actor, "finding.created", finding.id)
        return finding_view(db, finding)

    @app.get("/api/findings/{identifier}")
    def finding_detail(identifier: str, db: Db, _actor: Actor):
        finding = get(db, Finding, identifier)
        job = get(db, Job, finding.job_id)
        try:
            job_scope(db, job, config)
            authorized = True
        except HTTPException:
            authorized = False
        submission = db.scalar(
            select(Submission).where(Submission.finding_id == identifier)
        )
        report = latest_report(db, identifier)
        reviews = db.scalars(
            select(Review)
            .where(Review.finding_id == identifier)
            .order_by(Review.created_at.desc())
        )
        evidence = db.scalars(
            select(Evidence)
            .where(Evidence.finding_id == identifier)
            .order_by(Evidence.created_at.desc())
        )
        history = (
            db.scalars(
                select(SubmissionEvent)
                .where(SubmissionEvent.submission_id == submission.id)
                .order_by(SubmissionEvent.created_at.desc())
            )
            if submission
            else []
        )
        runs = db.scalars(
            select(AgentRun)
            .where(AgentRun.finding_id == identifier)
            .order_by(AgentRun.created_at.desc())
        )
        return {
            **finding_view(db, finding),
            "authorized": authorized,
            "options": options(finding),
            "evidence": list(map(view, evidence)),
            "reviews": list(map(view, reviews)),
            "report": view(report) if report else None,
            "submission": view(submission) if submission else None,
            "submission_options": sorted(SUBMISSION_FLOW[submission.status])
            if submission
            else [],
            "submission_history": list(map(view, history)),
            "agent_runs": list(map(view, runs)),
        }

    @app.post("/api/findings/{identifier}/reviews")
    def submit_review(identifier: str, data: ReviewInput, db: Db, actor: Actor):
        lock_control(db, require_running=False)
        finding = get(db, Finding, identifier)
        transition(db, actor, finding, data, config)
        return finding_view(db, finding)

    @app.post("/api/findings/{identifier}/evidence", status_code=201)
    def upload_evidence(
        identifier: str,
        db: Db,
        actor: Actor,
        file: Annotated[UploadFile, File()],
        description: Annotated[str, Form(min_length=1, max_length=6000)],
    ):
        lock_control(db)
        finding = get(db, Finding, identifier)
        job_scope(db, get(db, Job, finding.job_id), config)
        if finding.status not in WRITABLE_EVIDENCE:
            raise fail(409, "Evidence is frozen for this stage")
        data = file.file.read(config.evidence_max_bytes + 1)
        if not data or not description.strip():
            raise fail(422, "An evidence file and description are required")
        if len(data) > config.evidence_max_bytes:
            raise fail(413, "Evidence file is too large")
        checksum = hashlib.sha256(data).hexdigest()
        item = record(
            db,
            Evidence(
                finding_id=identifier,
                name=safe_filename(file.filename or ""),
                description=description.strip(),
                sha256=checksum,
                size=len(data),
                uploaded_by=actor.id,
            ),
        )
        nonce = os.urandom(12)
        db.add(
            EvidenceBlob(
                evidence_id=item.id,
                nonce=nonce,
                ciphertext=cipher.encrypt(nonce, data, item.id.encode()),
            )
        )
        audit(db, actor, "evidence.uploaded", item.id)
        return view(item)

    @app.get("/api/evidence/{identifier}/file")
    def download_evidence(identifier: str, db: Db, actor: Actor):
        item = get(db, Evidence, identifier)
        encrypted = get(db, EvidenceBlob, identifier)
        try:
            data = cipher.decrypt(
                encrypted.nonce, encrypted.ciphertext, item.id.encode()
            )
        except InvalidTag:
            raise fail(409, "Evidence integrity verification failed") from None
        if hashlib.sha256(data).hexdigest() != item.sha256:
            raise fail(409, "Evidence checksum verification failed")
        audit(db, actor, "evidence.downloaded", identifier)
        return Response(
            data,
            media_type="application/octet-stream",
            headers={
                "Content-Disposition": f'attachment; filename="{item.name}"',
            },
        )

    @app.post("/api/findings/{identifier}/report", status_code=201)
    def prepare_report(identifier: str, data: ReportInput, db: Db, actor: Actor):
        lock_control(db)
        finding = get(db, Finding, identifier)
        if finding.status != "report_draft":
            raise fail(409, "A report cannot be created at this stage")
        asset, rule = job_scope(db, get(db, Job, finding.job_id), config)
        program = get(db, Program, asset.program_id)
        previous = latest_report(db, identifier)
        report = record(
            db,
            Report(
                finding_id=identifier,
                created_by=actor.id,
                revision=previous.revision + 1 if previous else 1,
                snapshot=reporting.snapshot(db, finding, asset, program, rule, data),
            ),
        )
        finding.status = "report_quality_review"
        finding.updated_at = now()
        audit(db, actor, "report.revision_created", report.id, finding_id=identifier)
        return view(report)

    @app.get("/api/reports/{identifier}/export/{output_format}")
    def export_report(
        identifier: str,
        output_format: Literal["md", "html", "pdf"],
        db: Db,
        actor: Actor,
    ):
        report = get(db, Report, identifier)
        data, media = reporting.render(report, output_format)
        audit(db, actor, "report.exported", identifier, output_format=output_format)
        return Response(
            data,
            media_type=media,
            headers={
                "Content-Disposition": f'attachment; filename="disclosure-{report.revision}.{output_format}"',
            },
        )

    @app.post("/api/findings/{identifier}/submission", status_code=201)
    def enter_submission(identifier: str, data: SubmissionInput, db: Db, actor: Actor):
        lock_control(db)
        finding = get(db, Finding, identifier)
        job_scope(db, get(db, Job, finding.job_id), config)
        report = latest_report(db, identifier)
        if (
            finding.status != "approved_for_manual_submission"
            or not report
            or not report.approved_at
        ):
            raise fail(409, "An explicitly approved report is required")
        submission = record(
            db,
            Submission(
                finding_id=finding.id,
                report_id=report.id,
                external_reference=data.external_reference,
                status="submitted",
            ),
        )
        event = record(
            db,
            SubmissionEvent(
                submission_id=submission.id,
                actor_id=actor.id,
                status="submitted",
                notes=data.notes,
            ),
        )
        finding.status = "submitted"
        finding.updated_at = now()
        audit(db, actor, "submission.recorded", submission.id)
        notify(db, config, event.id, "submission_changed")
        return view(submission)

    @app.post("/api/submissions/{identifier}/status")
    def update_submission(
        identifier: str, data: SubmissionUpdate, db: Db, actor: Actor
    ):
        lock_control(db, require_running=False)
        submission = get(db, Submission, identifier)
        if data.status not in SUBMISSION_FLOW[submission.status]:
            raise fail(409, "Invalid disclosure status transition")
        if data.status == "reward_paid" and not db.scalar(
            select(Payment.id).where(Payment.submission_id == identifier).limit(1)
        ):
            raise fail(409, "Record an actual payment before selecting reward paid")
        event = record(
            db,
            SubmissionEvent(
                submission_id=identifier,
                actor_id=actor.id,
                status=data.status,
                notes=data.notes,
            ),
        )
        submission.status = data.status
        finding = get(db, Finding, submission.finding_id)
        if data.status in {"accepted", "rejected", "duplicate", "closed"}:
            finding.status = data.status
        if data.status in {"reward_pending", "reward_paid"}:
            finding.status = "reward_tracking"
        finding.updated_at = now()
        audit(db, actor, "submission.status_changed", identifier, status=data.status)
        notify(db, config, event.id, "submission_changed")
        return view(submission)

    @app.post("/api/submissions/{identifier}/payments", status_code=201)
    def enter_payment(identifier: str, data: PaymentInput, db: Db, actor: Actor):
        lock_control(db, require_running=False)
        submission = get(db, Submission, identifier)
        if submission.status not in {
            "accepted",
            "resolved",
            "cve_assigned",
            "reward_pending",
            "reward_paid",
        }:
            raise fail(409, "A program-accepted submission is required")
        item = record(
            db,
            Payment(
                submission_id=identifier, recorded_by=actor.id, **data.model_dump()
            ),
        )
        audit(db, actor, "payment.recorded", item.id)
        return view(item)

    @app.post("/api/memory", status_code=201)
    def add_memory(data: MemoryInput, db: Db, actor: Actor):
        if data.finding_id:
            get(db, Finding, data.finding_id)
        item = record(db, Memory(actor_id=actor.id, **data.model_dump()))
        audit(db, actor, "memory.recorded", item.id)
        return view(item)

    @app.get("/api/agents")
    def agent_list(db: Db, _actor: Actor):
        return [
            {
                **view(agent),
                "stages": agents.STAGE_ROLES[agent.slug],
                "tools": [],
                "input_fields": ["stage", "evidence_count", "review_count"],
                "output_decisions": agents.DECISIONS,
            }
            for agent in agents.current_agents(db)
        ]

    @app.post("/api/agents/{identifier}/configuration", status_code=201)
    def configure_agent(identifier: str, data: AgentInput, db: Db, actor: Admin):
        lock_control(db, require_running=False)
        agent = get(db, Agent, identifier)
        if agent.id not in {item.id for item in agents.current_agents(db)}:
            raise fail(409, "Use the current agent revision")
        revision = record(
            db,
            Agent(
                slug=agent.slug,
                version=agent.version + 1,
                name=agent.name,
                engine=agent.engine,
                **data.model_dump(),
            ),
        )
        audit(db, actor, "agent.configured", revision.id, slug=revision.slug)
        return view(revision)

    @app.post("/api/agents/{identifier}/checks", status_code=201)
    def request_agent_check(identifier: str, data: AgentRequest, request: Request):
        with factory.begin() as db:
            user, _ = identity(db, request)
            user_id = user.id
        run_id = agents.run_checklist(
            factory, user_id, identifier, data.finding_id, config
        )
        with factory.begin() as db:
            return view(get(db, AgentRun, run_id))

    @app.put("/api/control")
    def control(data: StopInput, db: Db, actor: Admin):
        stop_jobs(db, actor, data.stopped, config)
        return {"stopped": data.stopped}

    @app.get("/api/records/{collection}")
    def list_records(
        collection: str,
        db: Db,
        actor: Actor,
        offset: int = Query(0, ge=0),
        limit: int = Query(100, ge=1, le=200),
    ):
        model = COLLECTIONS.get(collection)
        if model is None:
            raise fail(404, "Unknown record collection")
        if collection in {"audit", "notifications"} and actor.role != "admin":
            raise fail(403, "Administrator access is required")
        order = (
            (Job.priority.desc(), Job.created_at.desc())
            if model is Job
            else (getattr(model, "created_at").desc(),)
        )
        results = []
        for item in db.scalars(
            select(model).order_by(*order).offset(offset).limit(limit)
        ):
            result = view(item)
            if isinstance(item, Rule):
                result["status"] = rule_status(db, item, config)
            if isinstance(item, Authorization):
                rule = get(db, Rule, item.rule_id)
                status = rule_status(db, rule, config)
                if item.revoked_at:
                    status = "revoked"
                elif item.expires_at <= now():
                    status = "expired"
                result["status"] = status
            results.append(result)
        return results

    static = Path(config.static_dir)
    if (static / "index.html").is_file():
        app.mount("/assets", StaticFiles(directory=static / "assets"), name="assets")

        @app.get("/{path:path}", include_in_schema=False)
        def frontend(path: str):
            if path == "api" or path.startswith("api/"):
                raise fail(404, "Route not found")
            return FileResponse(static / "index.html")

    return app
