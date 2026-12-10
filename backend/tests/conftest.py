import os
from pathlib import Path
from uuid import uuid4

import pytest
from alembic import command
from alembic.config import Config
from fastapi.testclient import TestClient
from sqlalchemy import create_engine, text
from sqlalchemy.engine import make_url
from sqlalchemy.orm import Session

from app.agents import seed_agents
from app.config import Settings
from app.database import connect
from app.main import create_app
from app.models import User
from app.security import PASSWORDS

PASSWORD = "a long fixture-only password"


@pytest.fixture
def config(tmp_path, monkeypatch):
    postgres = os.environ.get("TEST_POSTGRES_URL")
    schema = None
    if postgres:
        schema = f"console_test_{uuid4().hex}"
        admin = create_engine(postgres)
        with admin.begin() as conn:
            conn.execute(text(f"CREATE SCHEMA {schema}"))
        url = (
            make_url(postgres)
            .update_query_dict({"options": f"-csearch_path={schema}"})
            .render_as_string(hide_password=False)
        )
    else:
        url = f"sqlite:///{tmp_path / 'test.db'}"
    monkeypatch.setenv("DATABASE_URL", url)
    command.upgrade(Config(str(Path(__file__).parents[1] / "alembic.ini")), "head")
    settings = Settings(
        database_url=url,
        evidence_key=os.urandom(32),
        secure_cookie=False,
        static_dir="",
    )
    engine = connect(url)
    with Session(engine) as db, db.begin():
        for email, role in [
            ("admin@example.com", "admin"),
            ("reviewer@example.com", "researcher"),
        ]:
            db.add(User(email=email, role=role, password_hash=PASSWORDS.hash(PASSWORD)))
        seed_agents(db, settings)
    engine.dispose()
    yield settings
    if schema:
        with admin.begin() as conn:
            conn.execute(text(f"DROP SCHEMA {schema} CASCADE"))
        admin.dispose()


def signin(client, email="admin@example.com"):
    response = client.post("/api/session", json={"email": email, "password": PASSWORD})
    assert response.status_code == 200, response.text
    client.headers.update({"X-CSRF-Token": response.json()["csrf"]})
    return client


@pytest.fixture
def clients(config):
    app = create_app(config)
    with TestClient(app) as admin, TestClient(app) as reviewer:
        yield signin(admin), signin(reviewer, "reviewer@example.com")
