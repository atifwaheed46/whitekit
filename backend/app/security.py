import hashlib
import secrets
from collections import OrderedDict
from datetime import timedelta
from threading import Lock
from time import monotonic

from argon2 import PasswordHasher
from argon2.exceptions import VerificationError
from sqlalchemy import delete, select
from sqlalchemy.orm import Session as DatabaseSession

from app.models import Session, User, now

PASSWORDS = PasswordHasher()


def digest(token: str) -> str:
    return hashlib.sha256(token.encode()).hexdigest()


def authenticate(
    db: DatabaseSession, email: str, password: str, dummy_hash: str
) -> User | None:
    user = db.scalar(select(User).where(User.email == email.lower()))
    try:
        PASSWORDS.verify(user.password_hash if user else dummy_hash, password)
    except VerificationError:
        return None
    return user


def create_session(db: DatabaseSession, user: User) -> tuple[str, str]:
    token, csrf = secrets.token_urlsafe(32), secrets.token_urlsafe(32)
    db.execute(delete(Session).where(Session.expires_at <= now()))
    db.add(
        Session(
            user_id=user.id,
            token_hash=digest(token),
            csrf=csrf,
            expires_at=now() + timedelta(hours=8),
        )
    )
    return token, csrf


class RateLimit:
    def __init__(self, limit: int, seconds: int, max_clients: int = 4096):
        self.limit = limit
        self.seconds = seconds
        self.max_clients = max_clients
        self.clients: OrderedDict[str, tuple[float, int]] = OrderedDict()
        self.lock = Lock()

    def blocked(self, key: str) -> bool:
        with self.lock:
            current = monotonic()
            while self.clients:
                _, (first, _) = next(iter(self.clients.items()))
                if current - first < self.seconds:
                    break
                self.clients.popitem(last=False)
            bucket = self.clients.get(key)
            if bucket is None:
                if len(self.clients) >= self.max_clients:
                    return True
                self.clients[key] = (current, 1)
                return False
            started, count = bucket
            if count >= self.limit:
                return True
            self.clients[key] = (started, count + 1)
            return False
