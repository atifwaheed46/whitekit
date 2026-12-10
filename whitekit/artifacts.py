import io
import json
import os
import re
import sqlite3
import stat
import zipfile
from pathlib import Path, PurePosixPath
from typing import NamedTuple

from whitekit.config import Config, Error
from whitekit.scope import current_grant
from whitekit.storage import digest, event, identifier, put_blob, required, stamp

SECRET = re.compile(
    r"-----BEGIN [A-Z ]*PRIVATE KEY-----|\b(?:gh[pousr]_[\w-]{20,}|github_pat_[\w-]{20,}|"
    r"sk-(?:proj-)?[\w-]{20,}|AIza[\w-]{30,}|xox[baprs]-[\w-]{15,}|AKIA[A-Z0-9]{16})\b|"
    r"(?i:\b(?:api[_-]?key|secret|password|access[_-]?token)\s*[:=]\s*['\"][^'\"\s]{12,})"
)
SUFFIXES = {
    ".php",
    ".js",
    ".jsx",
    ".mjs",
    ".cjs",
    ".ts",
    ".tsx",
    ".json",
    ".yaml",
    ".yml",
    ".toml",
    ".ini",
    ".lock",
}
FILENAMES = {"composer.lock", "yarn.lock", "pnpm-lock.yaml", "readme.txt", "style.css"}
IGNORED = {
    ".git",
    ".svn",
    "node_modules",
    "__pycache__",
    "dist",
    "build",
    ".ssh",
    ".aws",
}


class File(NamedTuple):
    path: str
    data: bytes
    lines: int


def read_input(path: Path, cap: int, directory: int | None = None) -> bytes:
    try:
        fd = os.open(
            path, os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK, dir_fd=directory
        )
        with os.fdopen(fd, "rb") as stream:
            info = os.fstat(stream.fileno())
            if not stat.S_ISREG(info.st_mode) or info.st_size > cap:
                raise Error("Input exceeds the size limit or is not a regular file.")
            data = stream.read(cap + 1)
    except OSError:
        raise Error(
            "Cannot open input. Use an accessible regular file, not a symbolic link."
        ) from None
    if len(data) > cap:
        raise Error("Input exceeds the size limit.")
    return data


def text_input(path: Path, cap: int) -> str:
    try:
        return read_input(path, cap).decode("utf-8")
    except UnicodeError:
        raise Error("Expected UTF-8 text.") from None


def safe_path(name: str) -> str:
    clean = name.rstrip("/")
    parts = clean.split("/")
    if (
        not clean
        or len(clean) > 480
        or any(part in {"", ".", ".."} for part in parts)
        or "\\" in clean
        or ":" in clean
        or any(ord(char) < 32 or ord(char) == 127 for char in clean)
    ):
        raise Error("Unsafe path found in artifact.")
    return clean


def allowed(path: str) -> bool:
    entry = PurePosixPath(path)
    return not (set(entry.parts) & IGNORED or entry.name.startswith(".env")) and (
        entry.suffix.lower() in SUFFIXES or entry.name.lower() in FILENAMES
    )


def file_entry(path: str, data: bytes) -> File:
    try:
        content = data.decode("utf-8")
    except UnicodeError:
        raise Error("Selected source files must be UTF-8.") from None
    if "\x00" in content or SECRET.search(content):
        raise Error(
            "A selected source file contains suspected credentials or binary text. Remove it and retry."
        )
    return File(path, data, len(content.splitlines()))


def read_zip(path: Path, cfg: Config) -> tuple[list[File], str]:
    raw = read_input(path, cfg.max_artifact_bytes)
    files = []
    seen: set[str] = set()
    total = 0
    try:
        with zipfile.ZipFile(io.BytesIO(raw)) as archive:
            entries = archive.infolist()
            if len(entries) > cfg.max_files:
                raise Error("ZIP exceeds the entry limit.")
            for entry in entries:
                name = safe_path(entry.orig_filename)
                mode = stat.S_IFMT(entry.external_attr >> 16)
                normalized = name.casefold()
                if (
                    normalized in seen
                    or mode not in {0, stat.S_IFREG, stat.S_IFDIR}
                    or entry.flag_bits & 1
                ):
                    raise Error(
                        "ZIP contains duplicate, encrypted, or nonregular entries."
                    )
                seen.add(normalized)
                total += entry.file_size
                if (
                    total > cfg.max_artifact_bytes
                    or entry.file_size > cfg.max_file_bytes
                ):
                    raise Error("ZIP exceeds the expanded size limit.")
                if entry.file_size > 100 * max(entry.compress_size, 1024):
                    raise Error("ZIP compression ratio exceeds the limit.")
                if not entry.is_dir() and allowed(name):
                    with archive.open(entry) as stream:
                        data = stream.read(cfg.max_file_bytes + 1)
                    if len(data) != entry.file_size:
                        raise Error("ZIP entry size does not match the directory.")
                    files.append(file_entry(name, data))
    except (zipfile.BadZipFile, RuntimeError, NotImplementedError):
        raise Error("ZIP is corrupted or uses unsupported compression.") from None
    return files, digest(raw)


def read_directory(path: Path, cfg: Config) -> list[File]:
    files = []
    seen: set[str] = set()
    total = 0
    visited = 0
    if path.is_symlink() or not path.is_dir():
        raise Error("Use a real directory or a ZIP archive.")

    def walk_error(_error: OSError) -> None:
        raise Error("Cannot walk the artifact directory.")

    for base, dirs, names, descriptor in os.fwalk(
        path, follow_symlinks=False, onerror=walk_error
    ):
        visited += len(dirs) + len(names)
        if visited > cfg.max_files * 4:
            raise Error("Directory exceeds the entry limit.")
        dirs[:] = sorted(
            directory
            for directory in dirs
            if directory not in IGNORED and not directory.startswith(".")
        )
        for name in sorted(names):
            relative = safe_path((Path(base) / name).relative_to(path).as_posix())
            if not allowed(relative):
                continue
            if relative.casefold() in seen:
                raise Error("Case-insensitive path collision in artifact.")
            seen.add(relative.casefold())
            data = read_input(Path(name), cfg.max_file_bytes, descriptor)
            total += len(data)
            if total > cfg.max_artifact_bytes or len(files) >= cfg.max_files:
                raise Error("Directory exceeds the import limits.")
            files.append(file_entry(relative, data))
    return files


def import_artifact(
    db: sqlite3.Connection, key: bytes, cfg: Config, grant_ref: str, path: Path
) -> str:
    permission = current_grant(db, cfg, grant_ref)
    if path.suffix.lower() == ".zip" and not path.is_dir():
        files, source_hash = read_zip(path, cfg)
    else:
        files, source_hash = read_directory(path, cfg), None
    if not files:
        raise Error("Artifact has no supported source or manifest files.")
    files.sort(key=lambda entry: entry.path)
    if permission["category"] == "npm":
        manifests = [
            entry
            for entry in files
            if entry.path in {"package.json", "package/package.json"}
        ]
        try:
            manifest = json.loads(manifests[0].data) if len(manifests) == 1 else {}
        except ValueError:
            raise Error("The package manifest is not valid JSON.") from None
        if not isinstance(manifest, dict) or (
            manifest.get("name"),
            manifest.get("version"),
        ) != (permission["identifier"], permission["version"]):
            raise Error(
                "An unambiguous package.json must match the authorized package name and exact version."
            )
    fingerprint = digest(
        json.dumps(
            [[entry.path, digest(entry.data)] for entry in files], separators=(",", ":")
        ).encode()
    )
    current_grant(db, cfg, grant_ref)
    ref = identifier()
    db.execute(
        "INSERT INTO artifacts VALUES (?,?,?,?,?,?)",
        (ref, grant_ref, str(path.resolve()), fingerprint, source_hash, stamp()),
    )
    for entry in files:
        db.execute(
            "INSERT INTO files VALUES (?,?,?,?,?)",
            (
                ref,
                entry.path,
                entry.lines,
                len(entry.data),
                put_blob(db, key, entry.data),
            ),
        )
    event(db, "artifact_imported", ref, {"files": len(files)})
    return ref


def artifact(
    db: sqlite3.Connection, cfg: Config, ref: str
) -> tuple[sqlite3.Row, sqlite3.Row]:
    record = required(
        db.execute("SELECT * FROM artifacts WHERE id = ?", (ref,)).fetchone(),
        "Artifact",
    )
    return record, current_grant(db, cfg, record["grant_id"])


def renew_artifact(
    db: sqlite3.Connection, cfg: Config, ref: str, grant_ref: str
) -> None:
    existing = required(
        db.execute(
            "SELECT a.grant_id,g.category,g.identifier,g.version FROM artifacts a JOIN grants g ON a.grant_id=g.id WHERE a.id=?",
            (ref,),
        ).fetchone(),
        "Artifact",
    )
    permission = current_grant(db, cfg, grant_ref)
    if any(
        existing[field] != permission[field]
        for field in ("category", "identifier", "version")
    ):
        raise Error(
            "Renewal must match the artifact's exact category, identifier, and version."
        )
    db.execute("UPDATE artifacts SET grant_id=? WHERE id=?", (grant_ref, ref))
    event(
        db,
        "artifact_renewed",
        ref,
        {"prior": existing["grant_id"], "current": grant_ref},
    )
