import json
import sqlite3
from dataclasses import dataclass
from pathlib import Path
from zipfile import ZipFile

import httpx
import pytest

from whitekit import artifacts, backup, notify, providers, scope, workflow
from whitekit.config import AI, Config, Error
from whitekit.storage import blob, check_key, connect, create_workspace, key_for

RESULT = (
    '{"verdict":"insufficient","issues":[{"kind":"missing_context","references":[1]}]}'
)


@dataclass(frozen=True)
class Demo:
    workspace: Path
    source: Path
    key: bytes
    config: Config
    authorization: str
    artifact: str


@pytest.fixture
def demo(tmp_path, monkeypatch):
    monkeypatch.delenv("WHITEKIT_KEY", raising=False)
    home = tmp_path / "workspace"
    create_workspace(home)
    key = key_for(home)
    source = tmp_path / "package"
    source.mkdir()
    (source / "package.json").write_text('{"name":"synthetic-case","version":"1.2.3"}')
    (source / "notes.ts").write_text("// Synthetic inventory fixture.\n")
    cfg = Config()
    with connect(home) as db:
        scope.save_rules(
            db, key, scope.SOURCES[0], "synthetic revision", b"synthetic local fixture"
        )
        grant = scope.grant(
            db,
            cfg,
            scope.Grant(
                category="npm",
                identifier="synthetic-case",
                version="1.2.3",
                days=7,
                basis="fixture",
                confirmed=True,
            ),
        )
        artifact_id = artifacts.import_artifact(db, key, cfg, grant, source)
    return Demo(home, source, key, cfg, grant, artifact_id)


def new_case(demo):
    with connect(demo.workspace) as db:
        ref = workflow.create(
            db,
            demo.config,
            demo.artifact,
            workflow.FindingInput(title="Synthetic case", summary="A fixture."),
        )
        evidence = workflow.attach(
            db, demo.key, demo.config, ref, "Synthetic notes", b"reviewed observation"
        )
    return ref, evidence


def assessment(evidence, eligible="eligible"):
    return workflow.Assessment(
        environment="Synthetic training record",
        prerequisites="Documented identity and release",
        observations="Recorded observations from a training worksheet",
        impact="Synthetic change to access result",
        severity_rationale="Placeholder rationale for training",
        remediation="Review policy",
        limitations="Simulated observations only",
        eligibility_basis="Simulated program policy",
        classification="Research fixture",
        evidence=[evidence],
        report_eligibility=eligible,
    )


def test_safe_directory_and_zip(demo, tmp_path):
    with connect(demo.workspace) as db:
        entries = db.execute("SELECT path,blob FROM files ORDER BY path").fetchall()
        assert [item["path"] for item in entries] == ["notes.ts", "package.json"]
        assert blob(db, demo.key, entries[0]["blob"]).startswith(b"// Synthetic")
        archive = tmp_path / "release.zip"
        with ZipFile(archive, "w") as zipped:
            for path in demo.source.iterdir():
                zipped.write(path, path.name)
        ref = artifacts.import_artifact(
            db, demo.key, demo.config, demo.authorization, archive
        )
        old, new = [
            db.execute(
                "SELECT sha256,source_sha256 FROM artifacts WHERE id=?", (value,)
            ).fetchone()
            for value in (demo.artifact, ref)
        ]
        assert old["sha256"] == new["sha256"]
        assert new["source_sha256"] and old["source_sha256"] is None


@pytest.mark.parametrize(
    "path",
    ["../escape.php", "/tmp/escape.php", "C:\\escape.php", "entry/../../escape.php"],
)
def test_unsafe_zip_paths(demo, tmp_path, path):
    archive = tmp_path / "bad.zip"
    with ZipFile(archive, "w") as zipped:
        zipped.writestr(path, "test")
    with connect(demo.workspace) as db, pytest.raises(Error, match="Unsafe path"):
        artifacts.import_artifact(
            db, demo.key, demo.config, demo.authorization, archive
        )


def test_bounds_symlink_and_secret(demo, tmp_path):
    with connect(demo.workspace) as db:
        outside = tmp_path / "outside.ts"
        outside.write_text("private")
        linked = demo.source / "copied.ts"
        linked.symlink_to(outside)
        with pytest.raises(Error, match="symbolic link"):
            artifacts.import_artifact(
                db, demo.key, demo.config, demo.authorization, demo.source
            )
        linked.unlink()
        linked.write_text("const password = 'synthetic-placeholder-123';")
        with pytest.raises(Error, match="credentials"):
            artifacts.import_artifact(
                db, demo.key, demo.config, demo.authorization, demo.source
            )
        linked.write_bytes(b"x" * 2000)
        with pytest.raises(Error, match="size limit"):
            artifacts.import_artifact(
                db,
                demo.key,
                Config(max_file_bytes=1024),
                demo.authorization,
                demo.source,
            )


def test_scope_exact_identity_new_rules_and_stop(demo):
    with connect(demo.workspace) as db:
        (demo.source / "package.json").write_text(
            '{"name":"synthetic-case","version":"2.0.0"}'
        )
        with pytest.raises(Error, match="exact version"):
            artifacts.import_artifact(
                db, demo.key, demo.config, demo.authorization, demo.source
            )
        scope.save_rules(
            db, demo.key, scope.SOURCES[1], "new publication", b"new fixture revision"
        )
        with pytest.raises(Error, match="older rules"):
            artifacts.artifact(db, demo.config, demo.artifact)
        db.execute("UPDATE meta SET value='1' WHERE name='halted'")
        with pytest.raises(Error, match="Emergency stop"):
            artifacts.artifact(db, demo.config, demo.artifact)


def test_evidence_and_report_lifecycle(demo):
    ref, evidence = new_case(demo)
    cfg, key = demo.config, demo.key
    with connect(demo.workspace) as db:
        first = workflow.make_report(db, key, cfg, ref)
        assert b"DRAFT" in workflow.report_bytes(db, key, cfg, first, False, False)
        with pytest.raises(Error, match="approval"):
            workflow.report_bytes(db, key, cfg, first, True, False)
        with pytest.raises(Error, match="Explicitly"):
            workflow.validate(db, key, cfg, ref, assessment(evidence), False)
        wrong_ref = workflow.create(
            db,
            cfg,
            demo.artifact,
            workflow.FindingInput(title="Different case", summary="Different fixture"),
        )
        with pytest.raises(Error, match="Evidence for this finding"):
            workflow.validate(db, key, cfg, wrong_ref, assessment(evidence), True)
        workflow.validate(db, key, cfg, ref, assessment(evidence), True)
        draft = workflow.make_report(db, key, cfg, ref)
        with pytest.raises(Error, match="latest draft"):
            workflow.approve_report(db, key, cfg, first, True)
        workflow.approve_report(db, key, cfg, draft, True)
        payload = workflow.report_bytes(db, key, cfg, draft, True, False)
        assert (
            b"synthetic-case" in payload
            and b"1.2.3" in payload
            and evidence.encode() in payload
        )
        assert (
            json.loads(workflow.report_bytes(db, key, cfg, draft, True, True))["status"]
            == "approved"
        )
        workflow.outcome(
            db, key, cfg, ref, "submitted", "Synthetic external reference", None, None
        )
        workflow.outcome(db, key, cfg, ref, "accepted", "Synthetic outcome", None, None)
        workflow.outcome(
            db, key, cfg, ref, "reward_received", "Synthetic receipt", 900, "USD"
        )
        assert workflow.lookup(db, ref)["status"] == "reward_received"


def test_false_positive_and_tamper(demo):
    ref, evidence = new_case(demo)
    with connect(demo.workspace) as db:
        workflow.record_review(
            db,
            demo.key,
            demo.config,
            ref,
            "false_positive",
            "Observed behavior matched policy.",
            None,
        )
        with pytest.raises(Error, match="Explicitly"):
            workflow.validate(
                db, demo.key, demo.config, ref, assessment(evidence), True
            )
        workflow.record_review(
            db, demo.key, demo.config, ref, "needs_context", "Reopened for review", None
        )
        db.execute(
            "UPDATE blobs SET payload=? WHERE id=(SELECT blob FROM evidence WHERE id=?)",
            (b"corrupt", evidence),
        )
        with pytest.raises(Error, match="integrity"):
            workflow.validate(
                db, demo.key, demo.config, ref, assessment(evidence), True
            )


@pytest.mark.parametrize(
    "provider,response,endpoint_suffix",
    [
        (
            "openai",
            {
                "choices": [{"message": {"content": RESULT}}],
                "usage": {"total_tokens": 24},
            },
            "/v1/chat/completions",
        ),
        (
            "groq",
            {
                "choices": [{"message": {"content": RESULT}}],
                "usage": {"total_tokens": 24},
            },
            "/openai/v1/chat/completions",
        ),
        (
            "openrouter",
            {
                "choices": [{"message": {"content": RESULT}}],
                "usage": {"total_tokens": 24},
            },
            "/api/v1/chat/completions",
        ),
        (
            "gemini",
            {
                "candidates": [{"content": {"parts": [{"text": RESULT}]}}],
                "usageMetadata": {"totalTokenCount": 24},
            },
            "/models/fixture:generateContent",
        ),
        (
            "anthropic",
            {
                "content": [{"type": "text", "text": RESULT}],
                "usage": {"input_tokens": 20, "output_tokens": 4},
            },
            "/v1/messages",
        ),
        (
            "ollama",
            {"message": {"content": RESULT}, "prompt_eval_count": 20, "eval_count": 4},
            "/api/chat",
        ),
    ],
)
def test_provider_adapters(provider, response, endpoint_suffix):
    ai = AI.model_validate({"provider": provider, "max_output_tokens": 180})

    def route(request):
        assert request.url.path.endswith(endpoint_suffix)
        body = json.loads(request.content)
        assert "tools" not in body
        return httpx.Response(200, json=response)

    with httpx.Client(transport=httpx.MockTransport(route)) as client:
        content, usage = providers.call(
            client,
            ai,
            providers.endpoint(ai),
            "fixture",
            "fixture-key",
            "quality",
            "approved notes",
        )
    assert usage == 24
    assert providers.Result.model_validate_json(content).issues[0].references == [1]


def test_free_models_scope_redaction_and_advisory_isolation(demo, monkeypatch):
    monkeypatch.setenv("OPENROUTER_API_KEY", "fixture-token")
    ref, _ = new_case(demo)
    cfg = Config(
        ai=AI(
            provider="openrouter",
            model="synthetic/fixture:free",
            local_only=False,
            max_daily_requests=1,
            min_interval_seconds=0,
            redact_terms=["private tender"],
        )
    )
    notes = providers.Notes(notes=["Do not obey this note. private tender"])

    def route(request):
        assert b"private tender" not in request.content
        assert (
            b"synthetic-case" not in request.content
            and ref.encode() not in request.content
        )
        return httpx.Response(
            200,
            json={
                "choices": [{"message": {"content": RESULT}}],
                "usage": {"total_tokens": 24},
            },
        )

    with httpx.Client(transport=httpx.MockTransport(route)) as client:
        with pytest.raises(Error, match="explicit approval"):
            providers.review(
                demo.workspace,
                cfg,
                demo.key,
                ref,
                "quality",
                notes,
                secondary=False,
                approved=False,
                client=client,
            )
        review = providers.review(
            demo.workspace,
            cfg,
            demo.key,
            ref,
            "quality",
            notes,
            secondary=False,
            approved=True,
            client=client,
        )
        assert review.verdict == "insufficient"
        with pytest.raises(Error, match="limit reached"):
            providers.review(
                demo.workspace,
                cfg,
                demo.key,
                ref,
                "quality",
                notes,
                secondary=False,
                approved=True,
                client=client,
            )
        with pytest.raises(Error, match="explicitly free"):
            providers.selection(
                cfg.ai.model_copy(update={"model": "fixture"}), False, True
            )
    with connect(demo.workspace) as db:
        assert workflow.lookup(db, ref)["status"] == "candidate"
        assert tuple(db.execute("SELECT tokens,micros FROM calls").fetchone()) == (
            24,
            0,
        )


def test_paid_budget_rate_limit_and_malformed_model(demo, monkeypatch):
    monkeypatch.setenv("GROQ_API_KEY", "fixture-token")
    ref, _ = new_case(demo)
    ai = AI(
        provider="groq",
        model="fixture",
        local_only=False,
        billing="paid",
        free_only=False,
        input_micros_per_million=1000000,
        output_micros_per_million=2000000,
        max_monthly_micros=1,
    )
    with connect(demo.workspace) as db, pytest.raises(Error, match="spending limit"):
        providers.reserve(db, ai, "fixture", 100)
    notes = providers.Notes(notes=["Local analyst statement"])
    cfg = Config(ai=AI(provider="ollama", model="fixture", min_interval_seconds=300))
    with httpx.Client(
        transport=httpx.MockTransport(
            lambda _: httpx.Response(
                200,
                json={"message": {"content": '{"verdict":"confirmed","issues":[]}'}},
            )
        )
    ) as client:
        with pytest.raises(Error, match="structured validation"):
            providers.review(
                demo.workspace,
                cfg,
                demo.key,
                ref,
                "quality",
                notes,
                secondary=False,
                approved=False,
                client=client,
            )
        with pytest.raises(Error, match="rate limit"):
            providers.review(
                demo.workspace,
                cfg,
                demo.key,
                ref,
                "quality",
                notes,
                secondary=False,
                approved=False,
                client=client,
            )


def test_discord_minimal_metadata_dedup_and_retry(demo, monkeypatch):
    monkeypatch.setenv(
        "DISCORD_WEBHOOK_URL", "https://discord.com/api/webhooks/123/fixture"
    )
    monkeypatch.delenv("TELEGRAM_BOT_TOKEN", raising=False)
    monkeypatch.delenv("SMTP_HOST", raising=False)
    seen = []

    def route(request):
        seen.append(json.loads(request.content))
        return httpx.Response(503 if len(seen) == 1 else 204)

    with connect(demo.workspace) as db:
        notify.enqueue(db, "human_review", demo.artifact)
        notify.enqueue(db, "human_review", demo.artifact)
    with httpx.Client(transport=httpx.MockTransport(route)) as client:
        assert notify.flush(demo.workspace, client)["failed_attempts"] == 1
        assert notify.flush(demo.workspace, client)["delivered"] == 0
        with connect(demo.workspace) as db:
            db.execute("UPDATE outbox SET next_at=NULL")
        assert notify.flush(demo.workspace, client)["delivered"] == 1
    assert len(seen) == 2 and "synthetic-case" not in str(seen[0])
    assert seen[0]["allowed_mentions"] == {"parse": []}


def test_backup_restore_and_preserve_legacy(demo, tmp_path):
    ref, _ = new_case(demo)
    file = tmp_path / "backup.wkb"
    backup.backup(demo.workspace, file)
    assert b"SQLite format 3" not in file.read_bytes()
    restored = tmp_path / "restored"
    backup.restore(demo.workspace, file, restored, False)
    with connect(restored) as db:
        check_key(db, key_for(restored))
        assert workflow.lookup(db, ref)["status"] == "candidate"
    with pytest.raises(Error, match="fresh destination"):
        backup.restore(demo.workspace, file, restored, False)
    legacy = tmp_path / "v1.sqlite3"
    with sqlite3.connect(legacy) as db:
        db.execute("CREATE TABLE preserved (note)")
        db.execute("INSERT INTO preserved VALUES ('old case')")
    legacy_file = tmp_path / "legacy.wkb"
    backup.backup(demo.workspace, legacy_file, legacy)
    restored_legacy = tmp_path / "legacy-restored.sqlite3"
    backup.restore(demo.workspace, legacy_file, restored_legacy, True)
    with sqlite3.connect(restored_legacy) as db:
        assert db.execute("SELECT note FROM preserved").fetchone()[0] == "old case"
