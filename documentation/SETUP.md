# Setup

## PostgreSQL and Docker Compose

Copy `.env.example` to `.env`. Generate a random database password using `python -c 'import secrets; print(secrets.token_hex(24))'` and put it in both `POSTGRES_PASSWORD` and `DATABASE_URL`. Generate `EVIDENCE_KEY` separately using `python -c 'import base64, os; print(base64.urlsafe_b64encode(os.urandom(32)).decode())'`.

```sh
docker compose up --build -d
docker compose exec app python -m app.cli add-user admin@example.com --role admin
docker compose exec app python -m app.cli add-user reviewer@example.com
```

A reviewer account must belong to a different person for independent verification. Serve the app through your private TLS endpoint. The default loopback port is 3000. For a local HTTP development instance, explicitly set `SECURE_COOKIE=false`.

## Local development with SQLite

Install Python 3.12 and Node.js 24. In the frontend directory run `npm ci` and `npm run build`. In the backend directory run the following commands.

```sh
python -m venv .venv
. .venv/bin/activate
pip install -r requirements-dev.txt
export DATABASE_URL=sqlite:///research.db
export SECURE_COOKIE=false
export EVIDENCE_KEY="$(python -c 'import base64, os; print(base64.urlsafe_b64encode(os.urandom(32)).decode())')"
alembic upgrade head
python -m app.cli seed-agents
python -m app.cli add-user admin@example.com --role admin
python -m app.cli add-user reviewer@example.com
uvicorn app.main:create_app --factory --port 3000
```

Keep the key stable across restarts. Run `python -m app.cli worker` in a second shell with the same environment to expire jobs and process queued notifications. For a synthetic demo, use a separate empty database, set `DEMO_MODE=true`, and run `python -m app.cli demo` after migration. Open the app and choose **Open demo workspace**.
