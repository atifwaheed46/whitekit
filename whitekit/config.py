import os
import tomllib
from pathlib import Path
from typing import Annotated, Literal

from pydantic import BaseModel, ConfigDict, Field, StringConstraints, ValidationError

Provider = Literal[
    "off", "gemini", "openrouter", "groq", "openai", "anthropic", "ollama"
]
Text = Annotated[
    str, StringConstraints(strip_whitespace=True, min_length=1, max_length=12_000)
]
Label = Annotated[
    str, StringConstraints(strip_whitespace=True, min_length=1, max_length=180)
]


class Error(Exception):
    """A short, actionable message safe to print at the terminal."""


class StrictModel(BaseModel):
    model_config = ConfigDict(extra="forbid")


class AI(StrictModel):
    provider: Provider = "off"
    model: str = Field(default="", max_length=180)
    review_model: str = Field(default="", max_length=180)
    ollama_endpoint: str = "http://127.0.0.1:11434"
    free_only: bool = True
    billing: Literal["free", "paid"] = "free"
    local_only: bool = True
    timeout_seconds: int = Field(default=20, ge=1, le=120)
    max_context_bytes: int = Field(default=10_000, ge=256, le=40_000)
    max_output_tokens: int = Field(default=420, ge=128, le=2000)
    max_daily_requests: int = Field(default=10, ge=0, le=10_000)
    max_daily_tokens: int = Field(default=100_000, ge=0, le=10_000_000)
    max_monthly_micros: int = Field(default=0, ge=0, le=1_000_000_000)
    input_micros_per_million: int = Field(default=0, ge=0, le=1_000_000_000)
    output_micros_per_million: int = Field(default=0, ge=0, le=1_000_000_000)
    min_interval_seconds: int = Field(default=3, ge=0, le=300)
    max_attempts: int = Field(default=1, ge=1, le=3)
    max_agent_iterations: Literal[1] = 1
    redact_terms: list[str] = Field(default_factory=list, max_length=100)


class Config(StrictModel):
    scope_max_days: int = Field(default=30, ge=1, le=90)
    max_files: int = Field(default=800, ge=1, le=2000)
    max_file_bytes: int = Field(default=2_097_152, ge=1024, le=5_242_880)
    max_artifact_bytes: int = Field(default=31_457_280, ge=1024, le=83_886_080)
    ai: AI = Field(default_factory=AI)


def workspace(override: Path | None) -> Path:
    return (override or Path(os.getenv("WHITEKIT_HOME", ".whitekit"))).expanduser()


def read_config(path: Path) -> Config:
    config = path / "config.toml"
    try:
        return (
            Config.model_validate(tomllib.loads(config.read_text()))
            if config.exists()
            else Config()
        )
    except (OSError, ValueError, ValidationError):
        raise Error(
            "Check config.toml against the example. Values are omitted for privacy."
        ) from None
