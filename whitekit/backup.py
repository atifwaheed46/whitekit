import sqlite3
from pathlib import Path

from whitekit.artifacts import read_input
from whitekit.config import Error
from whitekit.storage import (
    check_key,
    decrypt,
    encrypt,
    key_for,
    private_write,
    sqlite_database,
)

MAGIC = b"WHITEKIT-BACKUP-2\n"
MAX_BACKUP = 256 * 1024**2


def backup(root: Path, output: Path, legacy: Path | None = None) -> None:
    key = key_for(root)
    source = legacy if legacy else root / "whitekit.sqlite3"
    kind = b"legacy-sqlite" if legacy else b"whitekit-v2"
    memory = sqlite3.connect(":memory:")
    try:
        with sqlite_database(source, read_only=True) as db:
            if not legacy:
                check_key(db, key)
            check_size(db)
            db.backup(memory)
        check_size(memory)
        contents = memory.serialize()
    finally:
        memory.close()
    private_write(output, MAGIC + encrypt(key, "backup", kind + b"\n" + contents))


def check_size(db: sqlite3.Connection) -> None:
    size = (
        db.execute("PRAGMA page_count").fetchone()[0]
        * db.execute("PRAGMA page_size").fetchone()[0]
    )
    if size > MAX_BACKUP:
        raise Error(
            "Database exceeds the built-in backup size limit. Use the offline procedure in SETUP.md."
        )


def restore(key_root: Path, source: Path, destination: Path, legacy: bool) -> None:
    key = key_for(key_root)
    data = read_input(source, MAX_BACKUP + 256)
    if not data.startswith(MAGIC):
        raise Error("Input is not a WhiteKit encrypted backup.")
    kind, _, contents = decrypt(key, "backup", data[len(MAGIC) :]).partition(b"\n")
    if kind != (b"legacy-sqlite" if legacy else b"whitekit-v2"):
        raise Error("Restore mode does not match the backup.")
    memory = sqlite3.connect(":memory:")
    try:
        memory.deserialize(contents)
        memory.execute("PRAGMA trusted_schema=OFF")
        if memory.execute("PRAGMA quick_check").fetchone()[0] != "ok":
            raise Error("Backup database failed its integrity check.")
        if not legacy:
            if memory.execute(
                "SELECT value FROM meta WHERE name='schema'"
            ).fetchone() != ("2",):
                raise Error("Backup schema does not match WhiteKit V2.")
            check_key(memory, key)
    finally:
        memory.close()
    if legacy:
        private_write(destination, contents)
    else:
        destination.mkdir(mode=0o700, parents=True, exist_ok=True)
        target = destination / "whitekit.sqlite3"
        if target.exists() or (destination / "key").exists():
            raise Error("Restore to a fresh destination directory.")
        import base64
        import os

        if not os.getenv("WHITEKIT_KEY"):
            private_write(destination / "key", base64.urlsafe_b64encode(key) + b"\n")
        private_write(target, contents)
