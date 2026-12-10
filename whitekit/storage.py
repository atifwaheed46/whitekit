import base64
import hashlib
import json
import os
import sqlite3
from collections.abc import Iterator
from contextlib import contextmanager
from datetime import UTC, datetime
from pathlib import Path
from uuid import uuid4

from cryptography.exceptions import InvalidTag
from cryptography.hazmat.primitives.ciphers.aead import AESGCM

from whitekit.config import Error

SCHEMA = """
CREATE TABLE meta (name TEXT PRIMARY KEY, value TEXT NOT NULL);
INSERT INTO meta VALUES ('schema', '2'), ('halted', '0');
CREATE TABLE blobs (id TEXT PRIMARY KEY, sha256 TEXT NOT NULL, nonce BLOB NOT NULL, payload BLOB NOT NULL);
CREATE TABLE rules (
    id TEXT PRIMARY KEY, created TEXT NOT NULL, source TEXT NOT NULL, revision TEXT NOT NULL,
    sha256 TEXT NOT NULL, blob TEXT NOT NULL REFERENCES blobs(id)
);
CREATE TABLE grants (
    id TEXT PRIMARY KEY, category TEXT NOT NULL, identifier TEXT NOT NULL, version TEXT NOT NULL,
    rule TEXT NOT NULL REFERENCES rules(id), expires TEXT NOT NULL, granted TEXT NOT NULL,
    basis TEXT NOT NULL, revoked INTEGER NOT NULL DEFAULT 0
);
CREATE TABLE artifacts (
    id TEXT PRIMARY KEY, grant_id TEXT NOT NULL REFERENCES grants(id),
    source TEXT NOT NULL, sha256 TEXT NOT NULL, source_sha256 TEXT, created TEXT NOT NULL
);
CREATE TABLE files (
    artifact TEXT NOT NULL REFERENCES artifacts(id), path TEXT NOT NULL, lines INTEGER NOT NULL,
    size INTEGER NOT NULL, blob TEXT NOT NULL REFERENCES blobs(id), PRIMARY KEY(artifact, path)
);
CREATE TABLE findings (
    id TEXT PRIMARY KEY, artifact TEXT NOT NULL REFERENCES artifacts(id), title TEXT NOT NULL,
    status TEXT NOT NULL, summary TEXT NOT NULL, created TEXT NOT NULL
);
CREATE TABLE evidence (
    id TEXT PRIMARY KEY, finding TEXT NOT NULL REFERENCES findings(id),
    label TEXT NOT NULL, blob TEXT NOT NULL REFERENCES blobs(id), created TEXT NOT NULL
);
CREATE TABLE events (
    seq INTEGER PRIMARY KEY, kind TEXT NOT NULL, subject TEXT NOT NULL,
    at TEXT NOT NULL, detail TEXT NOT NULL, blob TEXT REFERENCES blobs(id)
);
CREATE INDEX events_subject ON events(subject,kind,seq);
CREATE TABLE reports (
    id TEXT PRIMARY KEY, finding TEXT NOT NULL REFERENCES findings(id), revision INTEGER NOT NULL,
    rule TEXT NOT NULL REFERENCES rules(id), validation INTEGER REFERENCES events(seq),
    blob TEXT NOT NULL REFERENCES blobs(id), approved TEXT, UNIQUE(finding,revision)
);
CREATE TABLE calls (
    id TEXT PRIMARY KEY, at TEXT NOT NULL, provider TEXT NOT NULL, model TEXT NOT NULL,
    tokens INTEGER NOT NULL, micros INTEGER NOT NULL, status TEXT NOT NULL
);
CREATE INDEX calls_at ON calls(at);
CREATE TABLE outbox (
    id TEXT PRIMARY KEY, kind TEXT NOT NULL, subject TEXT NOT NULL, destination TEXT NOT NULL,
    status TEXT NOT NULL, attempts INTEGER NOT NULL DEFAULT 0, next_at TEXT, UNIQUE(kind,subject,destination)
);
"""


def now() -> datetime:
    return datetime.now(UTC)


def stamp() -> str:
    return now().isoformat(timespec="microseconds")


def identifier() -> str:
    return uuid4().hex


def digest(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def private_write(path: Path, data: bytes) -> None:
    descriptor = os.open(path, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600)
    try:
        with os.fdopen(descriptor, "wb") as stream:
            stream.write(data)
            stream.flush()
            os.fsync(stream.fileno())
    except BaseException:
        path.unlink(missing_ok=True)
        raise


def parse_key(encoded: str) -> bytes:
    try:
        key = base64.b64decode(encoded.strip(), altchars=b"-_", validate=True)
    except ValueError:
        raise Error("The workspace key must be URL-safe base64 for 32 bytes.") from None
    if len(key) != 32:
        raise Error("The workspace key must contain 32 bytes.")
    return key


def create_workspace(root: Path) -> None:
    root.mkdir(mode=0o700, parents=True, exist_ok=True)
    path = root / "whitekit.sqlite3"
    if path.exists():
        raise Error("Workspace already exists.")
    keyfile = root / "key"
    provided = os.getenv("WHITEKIT_KEY")
    if provided:
        parse_key(provided)
    elif not keyfile.exists():
        private_write(
            keyfile,
            base64.urlsafe_b64encode(AESGCM.generate_key(bit_length=256)) + b"\n",
        )
    key = key_for(root)
    private_write(path, b"")
    try:
        with connect(root) as database:
            database.executescript(SCHEMA)
            value = encrypt(key, "workspace", b"whitekit-v2")
            database.execute(
                "INSERT INTO meta VALUES ('keycheck', ?)",
                (base64.b64encode(value).decode(),),
            )
            database.commit()
    except BaseException:
        path.unlink(missing_ok=True)
        raise


def key_for(root: Path) -> bytes:
    encoded = os.getenv("WHITEKIT_KEY")
    if encoded is None:
        try:
            encoded = (root / "key").read_text()
        except OSError:
            raise Error(
                "Workspace key missing. Set WHITEKIT_KEY or restore the original key file."
            ) from None
    return parse_key(encoded)


@contextmanager
def connect(root: Path) -> Iterator[sqlite3.Connection]:
    path = root / "whitekit.sqlite3"
    if not path.is_file():
        raise Error("Workspace is missing. Run whitekit setup or restore a backup.")
    with sqlite_database(path) as db:
        yield db


@contextmanager
def sqlite_database(
    path: Path, *, read_only: bool = False
) -> Iterator[sqlite3.Connection]:
    mode = "ro" if read_only else "rw"
    db = sqlite3.connect(f"{path.resolve().as_uri()}?mode={mode}", uri=True, timeout=8)
    db.row_factory = sqlite3.Row
    try:
        db.execute("PRAGMA foreign_keys = ON")
        db.execute("PRAGMA trusted_schema = OFF")
        with db:
            yield db
    finally:
        db.close()


def encrypt(key: bytes, binding: str, ciphertext_source: bytes) -> bytes:
    nonce = os.urandom(12)
    return nonce + AESGCM(key).encrypt(nonce, ciphertext_source, binding.encode())


def decrypt(key: bytes, binding: str, payload: bytes) -> bytes:
    try:
        return AESGCM(key).decrypt(payload[:12], payload[12:], binding.encode())
    except (InvalidTag, ValueError):
        raise Error(
            "Encrypted data failed integrity verification. Check the workspace key."
        ) from None


def check_key(db: sqlite3.Connection, key: bytes) -> None:
    row = db.execute("SELECT value FROM meta WHERE name = 'keycheck'").fetchone()
    if not row or decrypt(key, "workspace", base64.b64decode(row[0])) != b"whitekit-v2":
        raise Error("Workspace key check failed.")


def put_blob(db: sqlite3.Connection, key: bytes, payload: bytes) -> str:
    ref = identifier()
    sealed = encrypt(key, ref, payload)
    db.execute(
        "INSERT INTO blobs VALUES (?, ?, ?, ?)",
        (ref, digest(payload), sealed[:12], sealed[12:]),
    )
    return ref


def blob(db: sqlite3.Connection, key: bytes, ref: str) -> bytes:
    row = required(
        db.execute("SELECT * FROM blobs WHERE id = ?", (ref,)).fetchone(),
        "Encrypted record",
    )
    data = decrypt(key, ref, row["nonce"] + row["payload"])
    if digest(data) != row["sha256"]:
        raise Error("Record hash mismatch.")
    return data


def required(row: sqlite3.Row | None, label: str) -> sqlite3.Row:
    if row is None:
        raise Error(f"{label} not found.")
    return row


def event(
    db: sqlite3.Connection,
    kind: str,
    subject: str,
    detail: dict,
    content: str | None = None,
) -> int:
    cursor = db.execute(
        "INSERT INTO events(kind,subject,at,detail,blob) VALUES (?,?,?,?,?)",
        (kind, subject, stamp(), json.dumps(detail, sort_keys=True), content),
    )
    assert cursor.lastrowid is not None
    return cursor.lastrowid


def running(db: sqlite3.Connection) -> None:
    if db.execute("SELECT value FROM meta WHERE name = 'halted'").fetchone()[0] != "0":
        raise Error(
            "Emergency stop is active. Use whitekit resume after reviewing the workspace."
        )
