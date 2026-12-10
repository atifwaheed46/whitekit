import base64
import os
from dataclasses import dataclass, field

DEMO_EMAIL = "demo@whitekit.test"


@dataclass(frozen=True)
class Settings:
    database_url: str = "sqlite:///research.db"
    evidence_key: bytes = field(default=b"", repr=False)
    secure_cookie: bool = True
    demo: bool = False
    rule_max_age_days: int = 90
    evidence_max_bytes: int = 5 * 1024 * 1024
    max_running_jobs: int = 5
    telegram_token: str = field(default="", repr=False)
    telegram_chat: str = field(default="", repr=False)
    ai_provider: str = ""
    ai_key: str = field(default="", repr=False)
    ai_model: str = ""
    ai_daily_micros: int = 0
    ai_monthly_micros: int = 0
    ai_job_micros: int = 0
    ai_engine_micros: int = 0
    ai_requests_per_day: int = 10
    ai_tokens_per_day: int = 20_000
    ai_input_price: int = 0
    ai_output_price: int = 0
    static_dir: str = "../frontend/dist"

    @classmethod
    def from_env(cls) -> "Settings":
        def boolean(name: str, default: bool) -> bool:
            value = os.environ.get(name)
            if value is None:
                return default
            if value not in {"true", "false"}:
                raise ValueError(f"{name} must be true or false")
            return value == "true"

        def number(name: str, default: int) -> int:
            value = int(os.environ.get(name, str(default)))
            if value < 0:
                raise ValueError(f"{name} must be nonnegative")
            return value

        key = base64.b64decode(
            os.environ.get("EVIDENCE_KEY", ""), altchars=b"-_", validate=True
        )
        if len(key) != 32:
            raise ValueError(
                "EVIDENCE_KEY must be a URL-safe base64 encoded 32-byte key"
            )
        return cls(
            database_url=os.environ.get("DATABASE_URL", "sqlite:///research.db"),
            evidence_key=key,
            secure_cookie=boolean("SECURE_COOKIE", True),
            demo=boolean("DEMO_MODE", False),
            rule_max_age_days=number("RULE_MAX_AGE_DAYS", 90),
            max_running_jobs=number("MAX_RUNNING_JOBS", 5),
            telegram_token=os.environ.get("TELEGRAM_BOT_TOKEN", ""),
            telegram_chat=os.environ.get("TELEGRAM_CHAT_ID", ""),
            ai_provider=os.environ.get("AI_PROVIDER", ""),
            ai_key=os.environ.get("AI_API_KEY", ""),
            ai_model=os.environ.get("AI_MODEL", ""),
            ai_daily_micros=number("AI_DAILY_MICROS", 0),
            ai_monthly_micros=number("AI_MONTHLY_MICROS", 0),
            ai_job_micros=number("AI_JOB_MICROS", 0),
            ai_engine_micros=number("AI_ENGINE_MICROS", 0),
            ai_requests_per_day=number("AI_REQUESTS_PER_DAY", 10),
            ai_tokens_per_day=number("AI_TOKENS_PER_DAY", 20_000),
            ai_input_price=number("AI_INPUT_PRICE", 0),
            ai_output_price=number("AI_OUTPUT_PRICE", 0),
            static_dir=os.environ.get("STATIC_DIR", "../frontend/dist"),
        )
