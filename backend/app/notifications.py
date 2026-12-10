from datetime import timedelta

import httpx
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.config import Settings
from app.models import Notification, now

MESSAGES = {
    "job_completed": "A review job was completed.",
    "approval_required": "A case requires a researcher approval.",
    "finding_awaiting_review": "A case is awaiting evidence review.",
    "validation_failed": "A validation record was marked failed.",
    "report_draft_ready": "A draft is awaiting researcher approval.",
    "agent_failed": "A checklist request failed.",
    "budget_warning": "A configured model budget is approaching its limit.",
    "emergency_stop": "Emergency stop activated.",
    "submission_changed": "A manual disclosure record changed status.",
}


def deliver_one(db: Session, config: Settings, client: httpx.Client) -> bool:
    if config.demo or not config.telegram_token or not config.telegram_chat:
        return False
    recent = db.scalar(
        select(Notification.id)
        .where(Notification.delivered_at > now() - timedelta(seconds=3))
        .limit(1)
    )
    if recent:
        return False
    item = db.scalar(
        select(Notification)
        .where(Notification.status == "pending", Notification.available_at <= now())
        .order_by(Notification.created_at)
        .limit(1)
        .with_for_update(skip_locked=True)
    )
    if item is None:
        return False
    item.attempts += 1
    delay = 15 * 2 ** (item.attempts - 1)
    try:
        response = client.post(
            f"https://api.telegram.org/bot{config.telegram_token}/sendMessage",
            json={
                "chat_id": config.telegram_chat,
                "text": f"Research Console\n\n{MESSAGES[item.kind]} Open the private dashboard for details.",
            },
        )
        if response.is_success and response.json().get("ok") is True:
            item.status = "delivered"
            item.delivered_at = now()
            return True
        if response.status_code == 429:
            retry_after = response.json().get("parameters", {}).get("retry_after")
            if isinstance(retry_after, int):
                delay = max(delay, min(retry_after, 3600))
        elif 400 <= response.status_code < 500:
            item.status = "failed"
            return True
    except (httpx.HTTPError, ValueError, AttributeError):
        pass
    item.status = "failed" if item.attempts >= 5 else "pending"
    item.available_at = now() + timedelta(seconds=delay)
    return True
