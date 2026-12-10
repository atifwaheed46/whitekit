import re
import sqlite3
from datetime import datetime, timedelta
from typing import Literal

from pydantic import field_validator

from whitekit.config import Config, Error, Label, StrictModel, Text
from whitekit.storage import (
    digest,
    event,
    identifier,
    now,
    put_blob,
    required,
    running,
    stamp,
)

SOURCES = (
    "https://patchstack.com/bug-bounty/",
    "https://patchstack.com/articles/bug-bounty-guidelines-rules/",
    "https://patchstack.com/database/",
    "https://patchstack.com/database/report",
)
Category = Literal["wordpress", "npm"]


class Grant(StrictModel):
    category: Category
    identifier: Label
    version: Label
    days: int
    basis: Text
    confirmed: bool

    @field_validator("version")
    @classmethod
    def exact_version(cls, version: str) -> str:
        if not re.fullmatch(r"[0-9][0-9A-Za-z.+-]{0,79}", version):
            raise ValueError("Enter a single exact release version.")
        return version


def save_rules(
    db: sqlite3.Connection, key: bytes, source: str, revision: str, data: bytes
) -> str:
    running(db)
    if (
        source not in SOURCES[:2]
        or not 1 <= len(revision.strip()) <= 180
        or not data.strip()
    ):
        raise Error(
            "Supply a dated revision and a nonempty snapshot from the official program or rules page."
        )
    ref = identifier()
    db.execute(
        "INSERT INTO rules VALUES (?,?,?,?,?,?)",
        (ref, stamp(), source, revision.strip(), digest(data), put_blob(db, key, data)),
    )
    event(db, "rules_recorded", ref, {})
    return ref


def latest_rules(db: sqlite3.Connection, cfg: Config) -> sqlite3.Row:
    rule = required(
        db.execute(
            "SELECT * FROM rules ORDER BY created DESC, rowid DESC LIMIT 1"
        ).fetchone(),
        "Rule snapshot",
    )
    if (
        datetime.fromisoformat(rule["created"]) + timedelta(days=cfg.scope_max_days)
        <= now()
    ):
        raise Error(
            "Rule snapshot expired. Record and verify the current official rules."
        )
    return rule


def grant(db: sqlite3.Connection, cfg: Config, data: Grant) -> str:
    running(db)
    if not data.confirmed or not 1 <= data.days <= cfg.scope_max_days:
        raise Error(
            "Confirm that the exact release is eligible and set a permitted validity period."
        )
    rule = latest_rules(db, cfg)
    ref = identifier()
    expiry = min(
        now() + timedelta(days=data.days),
        datetime.fromisoformat(rule["created"]) + timedelta(days=cfg.scope_max_days),
    )
    db.execute(
        """INSERT INTO grants(id,category,identifier,version,rule,expires,granted,basis)
           VALUES (?,?,?,?,?,?,?,?)""",
        (
            ref,
            data.category,
            data.identifier,
            data.version,
            rule["id"],
            expiry.isoformat(),
            stamp(),
            data.basis,
        ),
    )
    event(db, "scope_granted", ref, {})
    return ref


def current_grant(db: sqlite3.Connection, cfg: Config, ref: str) -> sqlite3.Row:
    running(db)
    entry = required(
        db.execute("SELECT * FROM grants WHERE id = ?", (ref,)).fetchone(),
        "Authorization",
    )
    if entry["revoked"] or datetime.fromisoformat(entry["expires"]) <= now():
        raise Error("Authorization has expired or was revoked.")
    if entry["rule"] != latest_rules(db, cfg)["id"]:
        raise Error(
            "Authorization is tied to an older rules revision. Renew it for the same release."
        )
    return entry


def revoke(db: sqlite3.Connection, ref: str) -> None:
    if not db.execute(
        "UPDATE grants SET revoked=1 WHERE id=? AND revoked=0", (ref,)
    ).rowcount:
        raise Error("An active authorization was not found.")
    event(db, "scope_revoked", ref, {})
