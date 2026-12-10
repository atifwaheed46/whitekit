import argparse
import getpass
import time

import httpx
from pydantic import EmailStr, TypeAdapter
from sqlalchemy import select, text
from sqlalchemy.orm import Session, sessionmaker

from app.agents import expire_agent_reservations, seed_agents
from app.config import Settings
from app.database import begin_write, connect
from app.models import User
from app.notifications import deliver_one
from app.security import PASSWORDS
from app.workflow import maintain_jobs


def add_user(db: Session, email: str, role: str) -> None:
    email = TypeAdapter(EmailStr).validate_python(email).lower()
    if db.scalar(select(User).where(User.email == email)):
        raise SystemExit("User already exists")
    password = getpass.getpass("Password (at least 14 characters): ")
    if not 14 <= len(password) <= 256 or password != getpass.getpass(
        "Repeat password: "
    ):
        raise SystemExit("Passwords must match and contain 14–256 characters")
    db.add(User(email=email, role=role, password_hash=PASSWORDS.hash(password)))


def maintenance(factory: sessionmaker[Session], cfg: Settings, once: bool) -> None:
    with httpx.Client(timeout=10, follow_redirects=False) as client:
        while True:
            with factory.begin() as db:
                begin_write(db)
                maintain_jobs(db, cfg)
                expire_agent_reservations(db)
            with factory.begin() as db:
                if db.get_bind().dialect.name == "postgresql":
                    db.execute(text("SELECT pg_advisory_xact_lock(1164364983)"))
                else:
                    begin_write(db)
                deliver_one(db, cfg, client)
            if once:
                break
            time.sleep(5)


def main() -> None:
    parser = argparse.ArgumentParser(description="Research Console administration")
    sub = parser.add_subparsers(dest="command", required=True)
    add = sub.add_parser("add-user")
    add.add_argument("email")
    add.add_argument("--role", choices=("admin", "researcher"), default="researcher")
    sub.add_parser("seed-agents")
    sub.add_parser("demo")
    worker = sub.add_parser("worker")
    worker.add_argument("--once", action="store_true")
    options = parser.parse_args()
    cfg = Settings.from_env()
    factory = sessionmaker(connect(cfg.database_url))
    if options.command == "worker":
        maintenance(factory, cfg, options.once)
        return
    with factory.begin() as db:
        begin_write(db)
        if options.command == "add-user":
            add_user(db, options.email, options.role)
        elif options.command == "seed-agents":
            seed_agents(db, cfg)
        else:
            from app.demo import seed_demo

            if not cfg.demo:
                raise SystemExit("Enable DEMO_MODE only for a separate demo database.")
            seed_demo(db, cfg)


if __name__ == "__main__":
    main()
