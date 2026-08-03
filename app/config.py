"""Environment-based application configuration."""

import os
from dataclasses import dataclass
from functools import lru_cache


def _as_bool(value: str) -> bool:
    return value.strip().lower() in {"1", "true", "yes", "on"}


@dataclass(frozen=True, slots=True)
class Settings:
    app_name: str
    app_env: str
    database_url: str
    auto_create_db: bool


@lru_cache
def get_settings() -> Settings:
    """Load settings once per process; tests can clear the cache if needed."""
    return Settings(
        app_name=os.getenv("APP_NAME", "Civic Docs API"),
        app_env=os.getenv("APP_ENV", "development"),
        database_url=os.getenv("DATABASE_URL", "sqlite:///./civic_docs.db"),
        auto_create_db=_as_bool(os.getenv("AUTO_CREATE_DB", "true")),
    )
