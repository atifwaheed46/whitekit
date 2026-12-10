import os
import re
import smtplib
import sqlite3
import ssl
from datetime import timedelta
from email.message import EmailMessage
from urllib.parse import urlsplit

import httpx

from whitekit.config import Error
from whitekit.storage import connect, identifier, now, running

EVENTS = {
    "task_completed": "Research artifact registered",
    "human_review": "Human review required",
    "missing_evidence": "Evidence or context required",
    "report_ready": "Report ready for final review",
    "scope_expired": "Scope authorization expired",
    "provider_unavailable": "AI provider unavailable",
    "quota_exhausted": "Provider quota exhausted",
    "budget_limit": "Model usage limit reached",
    "application_error": "WhiteKit command requires attention",
    "test": "WhiteKit notification test",
}


def destinations() -> list[str]:
    settings = {
        "discord": "DISCORD_WEBHOOK_URL",
        "telegram": "TELEGRAM_BOT_TOKEN",
        "smtp": "SMTP_HOST",
    }
    return [kind for kind, var in settings.items() if os.getenv(var)]


def enqueue(db: sqlite3.Connection, kind: str, subject: str) -> None:
    if kind not in EVENTS or not re.fullmatch(r"[a-z0-9_-]{1,64}", subject):
        raise Error("Notification event or identifier is invalid.")
    for dest in destinations():
        db.execute(
            "INSERT OR IGNORE INTO outbox(id,kind,subject,destination,status) VALUES (?,?,?,?,?)",
            (identifier(), kind, subject, dest, "pending"),
        )


def send(destination: str, text: str, client: httpx.Client) -> None:
    if destination == "discord":
        url = os.getenv("DISCORD_WEBHOOK_URL", "")
        parts = urlsplit(url)
        if (
            parts.scheme != "https"
            or parts.netloc != "discord.com"
            or parts.fragment
            or parts.query
            or not re.fullmatch(
                r"/api(?:/v\d+)?/webhooks/[0-9]+/[A-Za-z0-9_-]+", parts.path
            )
        ):
            raise Error("Use the official Discord webhook URL in DISCORD_WEBHOOK_URL.")
        response = client.post(
            url, json={"content": text, "allowed_mentions": {"parse": []}}
        )
    elif destination == "telegram":
        token, chat = (
            os.getenv("TELEGRAM_BOT_TOKEN", ""),
            os.getenv("TELEGRAM_CHAT_ID", ""),
        )
        if not re.fullmatch(r"[0-9]+:[A-Za-z0-9_-]+", token) or not re.fullmatch(
            r"-?[0-9]+", chat
        ):
            raise Error("Set a valid Telegram bot token and numeric chat ID.")
        response = client.post(
            f"https://api.telegram.org/bot{token}/sendMessage",
            json={"chat_id": chat, "text": text},
        )
    else:
        host = os.getenv("SMTP_HOST", "")
        sender, recipient = os.getenv("SMTP_FROM", ""), os.getenv("SMTP_TO", "")
        if not host or not sender or not recipient:
            raise Error("Set SMTP_HOST, SMTP_FROM and SMTP_TO.")
        message = EmailMessage()
        message["From"], message["To"], message["Subject"] = (
            sender,
            recipient,
            "WhiteKit status",
        )
        message.set_content(text)
        with smtplib.SMTP(host, int(os.getenv("SMTP_PORT", "587")), timeout=10) as smtp:
            smtp.starttls(context=ssl.create_default_context())
            if username := os.getenv("SMTP_USERNAME"):
                smtp.login(username, os.getenv("SMTP_PASSWORD", ""))
            smtp.send_message(message)
        return
    if not response.is_success:
        raise Error("Notification endpoint declined the message.")


def flush(
    root, client: httpx.Client, limit: int = 10, *, subject: str | None = None
) -> dict[str, int]:
    delivered = failed = 0
    for _ in range(limit):
        with connect(root) as db:
            db.execute("BEGIN IMMEDIATE")
            running(db)
            db.execute(
                "UPDATE outbox SET status='failed' WHERE status='sending' AND attempts>=3 AND next_at<=?",
                (now().isoformat(),),
            )
            entry = db.execute(
                """SELECT * FROM outbox WHERE status IN ('pending','sending') AND attempts<3
                   AND (next_at IS NULL OR next_at<=?) AND (? IS NULL OR subject=?) ORDER BY rowid LIMIT 1""",
                (now().isoformat(), subject, subject),
            ).fetchone()
            if entry is None:
                break
            attempts = entry["attempts"] + 1
            db.execute(
                "UPDATE outbox SET status='sending',attempts=?,next_at=? WHERE id=?",
                (attempts, (now() + timedelta(minutes=5)).isoformat(), entry["id"]),
            )
        expected = "delivered"
        try:
            send(
                entry["destination"],
                f"WhiteKit · {EVENTS[entry['kind']]} · {entry['subject']}",
                client,
            )
        except (httpx.HTTPError, Error, OSError, ValueError, smtplib.SMTPException):
            expected = "failed" if attempts >= 3 else "pending"
            failed += 1
        else:
            delivered += 1
        delay = (
            (now() + timedelta(seconds=30 * attempts)).isoformat()
            if expected == "pending"
            else None
        )
        with connect(root) as db:
            db.execute(
                "UPDATE outbox SET status=?,next_at=? WHERE id=? AND attempts=?",
                (expected, delay, entry["id"], attempts),
            )
    return {"delivered": delivered, "failed_attempts": failed}
