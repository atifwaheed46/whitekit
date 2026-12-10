# Setup and recovery

## Linux or Windows with WSL2

Install Python 3.12 or newer, Git, and the Python venv module using your distribution. On Windows, open a WSL2 Linux terminal and keep the workspace under its Linux filesystem so POSIX permissions and directory safeguards apply.

```sh
git clone --branch whitekit-v2 https://github.com/atifwaheed46/whitekit.git
cd whitekit
python3.12 -m venv .venv
. .venv/bin/activate
python -m pip install .
whitekit setup
cp -n config.example.toml .whitekit/config.toml
whitekit doctor
```

Keep `.whitekit/key` protected and backed up separately. For a key managed outside the workspace, set `WHITEKIT_KEY` before setup and continue supplying the same value. `WHITEKIT_HOME` or the leading `--workspace` option selects a separate workspace.

## Docker CLI

```sh
docker build -t whitekit-v2 .
docker volume create whitekit-state
docker run --rm --network none --read-only --cap-drop ALL \
  --security-opt no-new-privileges --memory 512m --pids-limit 64 \
  --mount type=volume,src=whitekit-state,dst=/state whitekit-v2 setup
```

Repeat with `doctor` or another offline CLI command. Mount a specific approved artifact read-only at a separate path for imports. Keep any separately researcher-operated environment isolated from this workspace, database, encryption key, and API or notification credentials. This image runs the review CLI.

## Preserve V1 records

1. Keep the original database, deployment settings, and evidence key. V1's starting checkout is available at `d1bf7ff`.
2. For V1 SQLite, take an online snapshot using the V2 backup command. It reads the old database and stores an encrypted copy, including its transactionally consistent contents. Keep the V1 evidence key separately as well as the V2 backup key.
3. For V1 PostgreSQL, take a custom-format dump before making deployment changes. From the original V1 Compose project run `(umask 077; docker compose exec -T db pg_dump -U console -Fc research > whitekit-v1.dump)`. Store it on encrypted storage with separate recovery material. Check it with `pg_restore --list whitekit-v1.dump`. Recover into a fresh PostgreSQL instance using V1's version of the app. The old Git revision contains its dependencies and Alembic migrations.
4. Set up V2 with a fresh workspace. Legacy records remain available from a restored V1 database. Re-enter active scope and selectively carry over reviewed evidence into V2 with its import and evidence commands.

```sh
whitekit backup v1-archive.wkb --legacy-sqlite /path/to/old/research.db
whitekit restore v1-archive.wkb --legacy --to v1-recovered.sqlite3
```

## V2 recovery

```sh
whitekit backup casework.wkb
whitekit restore casework.wkb --to recovered-workspace
whitekit --workspace recovered-workspace doctor
```

Restore requires the original V2 key. Supply it with `WHITEKIT_KEY` if the original workspace is unavailable. The encrypted snapshot excludes configuration and key files. Restore to a fresh directory and reinstall the TOML settings separately. Backups above 256 MiB can be managed offline by stopping all CLI activity, copying the complete workspace to encrypted storage, and testing a copy with `doctor`.
