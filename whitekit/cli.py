import argparse
import json
import shutil
import sqlite3
import sys
from pathlib import Path

import httpx
from pydantic import ValidationError

from whitekit import artifacts, backup, notify, providers, scope, workflow
from whitekit.config import Config, Error, read_config, workspace
from whitekit.storage import (
    blob,
    check_key,
    connect,
    create_workspace,
    event,
    identifier,
    key_for,
    private_write,
    put_blob,
    running,
    stamp,
)


def subcommands(parser, name: str, help_text: str):
    parent = parser.add_parser(name, help=help_text)
    return parent.add_subparsers(dest="action", required=True)


def parser() -> argparse.ArgumentParser:
    root = argparse.ArgumentParser(
        prog="whitekit", description="Local software evidence review and disclosure."
    )
    root.add_argument(
        "--workspace",
        type=Path,
        help="Workspace path, in place of WHITEKIT_HOME or .whitekit",
    )
    root.add_argument("--version", action="version", version="WhiteKit 2.0.0")
    commands = root.add_subparsers(dest="command", required=True)
    for name, help_text in {
        "setup": "Create a personal SQLite workspace and encryption key",
        "doctor": "Check SQLite, encryption, and optional integrations",
        "config": "Show active nonsecret settings",
        "costs": "List reserved or recorded provider usage",
        "stop": "Activate the emergency stop",
        "resume": "Explicitly clear the emergency stop",
    }.items():
        commands.add_parser(name, help=help_text)
    auth = subcommands(
        commands, "scope", "Record rules and authorize exact software releases"
    )
    rules = auth.add_parser("rules")
    rules.add_argument("--source", choices=scope.SOURCES[:2], required=True)
    rules.add_argument("--revision", required=True)
    rules.add_argument("--file", required=True, type=Path)
    rules.add_argument("--attest-current", action="store_true")
    grant = auth.add_parser("grant")
    grant.add_argument("--category", choices=["wordpress", "npm"], required=True)
    grant.add_argument("--identifier", required=True)
    grant.add_argument("--version", required=True)
    grant.add_argument("--days", type=int, default=7)
    grant.add_argument("--basis", required=True)
    grant.add_argument(
        "--confirm",
        action="store_true",
        help="Attest that this exact release is authorized",
    )
    auth.add_parser("list")
    auth.add_parser("revoke").add_argument("authorization")
    renew = auth.add_parser("renew")
    renew.add_argument("artifact")
    renew.add_argument("authorization")

    import_cmd = commands.add_parser(
        "import", help="Register a local source directory or ZIP"
    )
    import_cmd.add_argument("path", type=Path)
    import_cmd.add_argument("--authorization", required=True)

    finding = subcommands(
        commands, "findings", "Manage candidate findings and manually recorded outcomes"
    )
    finding.add_parser("list")
    finding.add_parser("show").add_argument("finding")
    add = finding.add_parser("add")
    add.add_argument("artifact")
    add.add_argument("--title", required=True)
    add.add_argument("--summary-file", required=True, type=Path)
    decide = finding.add_parser("decision")
    decide.add_argument("finding")
    decide.add_argument("status", choices=workflow.REVIEW_STATES)
    decide.add_argument("--reason-file", required=True, type=Path)
    decide.add_argument("--advisory")
    outcome = finding.add_parser("outcome")
    outcome.add_argument("finding")
    outcome.add_argument(
        "status", choices=sorted(set().union(*workflow.OUTCOMES.values()))
    )
    outcome.add_argument("--reference", required=True)
    outcome.add_argument("--amount-minor", type=int)
    outcome.add_argument("--currency")

    evidence = subcommands(
        commands, "evidence", "Attach, list, or export encrypted case evidence"
    )
    evidence_add = evidence.add_parser("add")
    evidence_add.add_argument("finding")
    evidence_add.add_argument("path", type=Path)
    evidence_add.add_argument("--label")
    evidence.add_parser("list").add_argument("finding")
    save = evidence.add_parser("export")
    save.add_argument("evidence")
    save.add_argument("output", type=Path)

    review = subcommands(
        commands,
        "review",
        "Review imported files, observations, or selected analyst notes",
    )
    review.add_parser("inventory").add_argument("artifact")
    source = review.add_parser("file")
    source.add_argument("artifact")
    source.add_argument("path")
    source.add_argument("output", type=Path)
    preview = review.add_parser("preview-notes")
    preview.add_argument("notes", type=Path)
    observations = review.add_parser("observations")
    observations.add_argument("artifact")
    observations.add_argument("path", type=Path)
    advisory = review.add_parser("advisory")
    advisory.add_argument("subject")
    advisory.add_argument("--role", choices=list(providers.ROLES), required=True)
    advisory.add_argument("--notes", required=True, type=Path)
    advisory.add_argument("--approve-external", action="store_true")
    advisory.add_argument("--secondary", action="store_true")

    validation = commands.add_parser(
        "validate", help="Record explicitly confirmed human validation"
    )
    validation.add_argument("finding")
    validation.add_argument("--assessment", required=True, type=Path)
    validation.add_argument("--confirm-observed-impact", action="store_true")

    report = subcommands(
        commands, "report", "Create, approve, or export a report revision"
    )
    report.add_parser("draft").add_argument("finding")
    approval = report.add_parser("approve")
    approval.add_argument("report")
    approval.add_argument("--confirm", action="store_true")
    render = report.add_parser("export")
    render.add_argument("report")
    render.add_argument("output", type=Path)
    render.add_argument("--final", action="store_true")
    render.add_argument("--format", choices=["markdown", "json"], default="markdown")

    history = commands.add_parser("history", help="List local research activity")
    history.add_argument("--subject")
    history.add_argument("--record", type=int)
    history.add_argument("--output", type=Path)
    notification = subcommands(
        commands, "notify", "Queue a test or deliver pending status notices"
    )
    notification.add_parser("test")
    notification.add_parser("send")
    make_backup = commands.add_parser(
        "backup", help="Write an encrypted SQLite snapshot"
    )
    make_backup.add_argument("output", type=Path)
    make_backup.add_argument("--legacy-sqlite", type=Path)
    recover = commands.add_parser(
        "restore", help="Restore to a new directory or legacy database file"
    )
    recover.add_argument("backup", type=Path)
    recover.add_argument("--to", required=True, type=Path)
    recover.add_argument("--legacy", action="store_true")
    return root


def rows(db: sqlite3.Connection, query: str, arguments: tuple = ()) -> list[dict]:
    return [dict(row) for row in db.execute(query, arguments)]


def import_observations(db, key, cfg, args):
    artifacts.artifact(db, cfg, args.artifact)
    data = artifacts.read_input(args.path, cfg.max_file_bytes)
    try:
        parsed = json.loads(data)
        if isinstance(parsed, dict) and isinstance(parsed.get("runs"), list):
            count = sum(len(run.get("results", [])) for run in parsed["runs"])
        elif isinstance(parsed, list):
            count = len(parsed)
        elif isinstance(parsed, dict) and isinstance(parsed.get("results"), list):
            count = len(parsed["results"])
        else:
            raise ValueError()
    except (ValueError, TypeError, AttributeError, RecursionError):
        raise Error(
            "Use SARIF with a runs array, or JSON with a results array."
        ) from None
    record = event(
        db,
        "unconfirmed_observations",
        args.artifact,
        {"count": count},
        put_blob(db, key, data),
    )
    return {"observation_record": record, "unconfirmed": count}


def scope_command(db, key, cfg: Config, args):
    if args.action == "rules":
        if not args.attest_current:
            raise Error("Review the current official rules and pass --attest-current.")
        snapshot = artifacts.text_input(args.file, cfg.max_file_bytes)
        return {
            "rule": scope.save_rules(
                db, key, args.source, args.revision, snapshot.encode()
            )
        }
    if args.action == "list":
        return {
            "rules": rows(
                db,
                "SELECT id,source,revision,sha256,created FROM rules ORDER BY created DESC",
            ),
            "authorizations": rows(
                db,
                "SELECT id,category,identifier,version,expires,revoked FROM grants ORDER BY granted DESC",
            ),
        }
    if args.action == "grant":
        data = scope.Grant.model_validate(
            {
                field: getattr(args, field)
                for field in ("category", "identifier", "version", "days", "basis")
            }
            | {"confirmed": args.confirm}
        )
        return {"authorization": scope.grant(db, cfg, data)}
    if args.action == "revoke":
        scope.revoke(db, args.authorization)
    else:
        artifacts.renew_artifact(db, cfg, args.artifact, args.authorization)
    return {"scope": args.action}


def finding_command(db, key, cfg: Config, args):
    if args.action == "list":
        return rows(
            db,
            "SELECT id,artifact,title,status,created FROM findings ORDER BY created DESC",
        )
    if args.action == "show":
        return dict(workflow.lookup(db, args.finding))
    if args.action == "add":
        data = workflow.FindingInput(
            title=args.title, summary=artifacts.text_input(args.summary_file, 12_000)
        )
        ref = workflow.create(db, cfg, args.artifact, data)
        notify.enqueue(db, "human_review", ref)
        return {"finding": ref}
    if args.action == "decision":
        reason = artifacts.text_input(args.reason_file, 12_000).strip()
        if not reason:
            raise Error("Document the review decision rationale.")
        workflow.record_review(
            db, key, cfg, args.finding, args.status, reason, args.advisory
        )
        if args.status in {"needs_context", "insufficient_evidence"}:
            notify.enqueue(db, "missing_evidence", args.finding)
    else:
        if not args.reference.strip() or len(args.reference) > 1024:
            raise Error("Supply a short reference for the manual outcome.")
        workflow.outcome(
            db,
            key,
            cfg,
            args.finding,
            args.status,
            args.reference,
            args.amount_minor,
            args.currency,
        )
    return {"status": args.status}


def evidence_command(db, key, cfg: Config, args):
    if args.action == "add":
        data = artifacts.read_input(args.path, cfg.max_file_bytes)
        return {
            "evidence": workflow.attach(
                db, key, cfg, args.finding, args.label or args.path.name, data
            )
        }
    if args.action == "list":
        workflow.lookup(db, args.finding)
        return rows(
            db,
            """SELECT e.id,e.label,b.sha256,e.created FROM evidence e JOIN blobs b ON b.id=e.blob
                        WHERE e.finding=? ORDER BY e.created""",
            (args.finding,),
        )
    row = db.execute(
        "SELECT blob FROM evidence WHERE id=?", (args.evidence,)
    ).fetchone()
    if row is None:
        raise Error("Evidence not found.")
    private_write(args.output, blob(db, key, row[0]))
    return {"written": str(args.output)}


def execute(db, key, cfg: Config, args):
    match args.command:
        case "scope":
            return scope_command(db, key, cfg, args)
        case "import":
            ref = artifacts.import_artifact(db, key, cfg, args.authorization, args.path)
            notify.enqueue(db, "task_completed", ref)
            return {"artifact": ref}
        case "findings":
            return finding_command(db, key, cfg, args)
        case "evidence":
            return evidence_command(db, key, cfg, args)
        case "review":
            if args.action == "observations":
                return import_observations(db, key, cfg, args)
            record, grant = artifacts.artifact(db, cfg, args.artifact)
            if args.action == "file":
                source = db.execute(
                    "SELECT blob FROM files WHERE artifact=? AND path=?",
                    (args.artifact, args.path),
                ).fetchone()
                if source is None:
                    raise Error("Source file is absent from this artifact.")
                payload = blob(db, key, source["blob"])
                private_write(args.output, payload)
                event(db, "source_reviewed", args.artifact, {"path": args.path})
                return {
                    "written": str(args.output),
                    "lines": len(payload.decode().splitlines()),
                }
            files = rows(
                db,
                """SELECT f.path,f.lines,f.size,f.blob,b.sha256 FROM files f JOIN blobs b ON b.id=f.blob
                             WHERE f.artifact=? ORDER BY f.path""",
                (args.artifact,),
            )
            for entry in files:
                blob(db, key, entry.pop("blob"))
            fingerprints = [[entry["path"], entry["sha256"]] for entry in files]
            if (
                artifacts.digest(
                    json.dumps(fingerprints, separators=(",", ":")).encode()
                )
                != record["sha256"]
            ):
                raise Error("Artifact inventory hash mismatch.")
            event(db, "inventory_reviewed", args.artifact, {"files": len(files)})
            return {
                "artifact": dict(record),
                "version": grant["version"],
                "files": files,
            }
        case "validate":
            assessment = workflow.Assessment.model_validate_json(
                artifacts.read_input(args.assessment, 100_000)
            )
            return {
                "validation": workflow.validate(
                    db, key, cfg, args.finding, assessment, args.confirm_observed_impact
                )
            }
        case "report":
            if args.action == "draft":
                report = workflow.make_report(db, key, cfg, args.finding)
                notify.enqueue(db, "report_ready", report)
                return {"report": report}
            if args.action == "approve":
                workflow.approve_report(db, key, cfg, args.report, args.confirm)
                return {"approved": args.report}
            payload = workflow.report_bytes(
                db, key, cfg, args.report, args.final, args.format == "json"
            )
            private_write(args.output, payload)
            return {"written": str(args.output)}
        case "history":
            if args.record is not None or args.output is not None:
                if args.record is None or args.output is None or args.subject:
                    raise Error("Provide --record and --output together.")
                entry = db.execute(
                    "SELECT blob FROM events WHERE seq=?", (args.record,)
                ).fetchone()
                if not entry or not entry["blob"]:
                    raise Error("History record has no attachment.")
                private_write(args.output, blob(db, key, entry["blob"]))
                return {"written": str(args.output)}
            query = "SELECT seq,kind,subject,at,detail FROM events"
            where = " WHERE subject=?" if args.subject else ""
            entries = rows(
                db,
                query + where + " ORDER BY seq DESC LIMIT 100",
                (args.subject,) if args.subject else (),
            )
            for entry in entries:
                entry["detail"] = json.loads(entry["detail"])
            return entries
        case "costs":
            return rows(
                db,
                """SELECT substr(at,1,7) month,provider,status,COUNT(*) requests,SUM(tokens) tokens,SUM(micros) estimated_usd_micros
                               FROM calls GROUP BY month,provider,status ORDER BY month DESC""",
            )
        case "stop" | "resume":
            stop = args.command == "stop"
            db.execute(
                "UPDATE meta SET value=? WHERE name='halted'", ("1" if stop else "0",)
            )
            event(db, args.command, "workspace", {})
            return {"halted": stop}
        case _:
            raise Error("Unknown command.")


def run(args):
    root = workspace(args.workspace)
    if args.command == "setup":
        create_workspace(root)
        return {"workspace": str(root), "settings": str(root / "config.toml")}
    cfg = read_config(root)
    if args.command == "config":
        safe = cfg.model_dump()
        safe["ai"].pop("redact_terms")
        return safe | {"workspace": str(root)}
    if args.command == "restore":
        backup.restore(root, args.backup, args.to, args.legacy)
        return {"restored": str(args.to)}
    if args.command == "backup":
        backup.backup(root, args.output, args.legacy_sqlite)
        return {"backup": str(args.output)}
    if args.command == "review" and args.action == "preview-notes":
        notes = providers.Notes.model_validate_json(
            artifacts.read_input(args.notes, 100_000)
        )
        return {"notes": providers.redact(notes, cfg.ai)}
    key = key_for(root)
    if args.command == "doctor":
        with connect(root) as db:
            check_key(db, key)
            result = db.execute("PRAGMA quick_check").fetchone()[0]
        return {
            "sqlite": result,
            "encryption": "key verified",
            "docker_cli": bool(shutil.which("docker")),
            "provider": cfg.ai.provider,
            "notification_destinations": notify.destinations(),
        }
    if args.command == "notify":
        test_id = None
        with connect(root) as db:
            check_key(db, key)
            db.execute("BEGIN IMMEDIATE")
            running(db)
            if args.action == "test":
                if not notify.destinations():
                    raise Error(
                        "Configure a notification destination before sending a test."
                    )
                test_id = identifier()
                notify.enqueue(db, "test", test_id)
            else:
                for entry in db.execute(
                    "SELECT id FROM grants WHERE expires<=? AND revoked=0", (stamp(),)
                ):
                    notify.enqueue(db, "scope_expired", entry["id"])
        with httpx.Client(
            timeout=10, follow_redirects=False, trust_env=False
        ) as client:
            queued = notify.flush(root, client, subject=test_id)
        if queued["failed_attempts"]:
            raise Error(
                "A notification attempt failed. Check configuration and retry after the queue delay."
            )
        return queued
    if args.command == "review" and args.action == "advisory":
        with connect(root) as db:
            check_key(db, key)
        notes = providers.Notes.model_validate_json(
            artifacts.read_input(args.notes, 100_000)
        )
        with httpx.Client(
            timeout=cfg.ai.timeout_seconds, follow_redirects=False, trust_env=False
        ) as client:
            try:
                return providers.review(
                    root,
                    cfg,
                    key,
                    args.subject,
                    args.role,
                    notes,
                    secondary=args.secondary,
                    approved=args.approve_external,
                    client=client,
                ).model_dump()
            except providers.ProviderError as exc:
                with connect(root) as db:
                    notify.enqueue(db, exc.event_kind, args.subject)
                raise
    with connect(root) as db:
        db.execute("BEGIN IMMEDIATE")
        check_key(db, key)
        return execute(db, key, cfg, args)


def main() -> int:
    args = parser().parse_args()
    try:
        print(json.dumps(run(args), indent=2))
        return 0
    except KeyboardInterrupt:
        print(
            "Interrupted. Any unfinished local transaction was rolled back.",
            file=sys.stderr,
        )
        return 130
    except Error as exc:
        print(f"WhiteKit: {exc}", file=sys.stderr)
    except ValidationError as exc:
        fields = ", ".join(
            ".".join(str(part) for part in error["loc"])
            for error in exc.errors(include_input=False)
        )
        print(
            f"WhiteKit: Check required values in {fields or 'the input document'}.",
            file=sys.stderr,
        )
    except FileExistsError:
        print(
            "WhiteKit: The destination already exists. Choose a new path.",
            file=sys.stderr,
        )
    except (OSError, sqlite3.Error, OverflowError, UnicodeError, RecursionError):
        if notify.destinations() and args.command != "notify":
            try:
                root = workspace(args.workspace)
                with connect(root) as db:
                    check_key(db, key_for(root))
                    notify.enqueue(db, "application_error", "workspace")
            except (Error, OSError, sqlite3.Error):
                pass
        print(
            "WhiteKit: Storage operation failed. Check the workspace path, permissions, and database.",
            file=sys.stderr,
        )
    return 1


if __name__ == "__main__":
    sys.exit(main())
