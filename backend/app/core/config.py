from __future__ import annotations

import logging
import os
from functools import lru_cache
from pathlib import Path
from typing import List

from pydantic import field_validator
from pydantic_settings import BaseSettings, SettingsConfigDict

logger = logging.getLogger("aiverse.config")

BACKEND_DIR = Path(__file__).resolve().parents[2]
IS_VERCEL = bool(os.getenv("VERCEL"))
DATA_DIR = Path("/tmp/aiverse") if IS_VERCEL else BACKEND_DIR / "data"

_INSECURE_DEFAULTS = {
    "aiverse-dev-secret-key-change-in-production-9f8e7d6c",
    "change-me-to-a-long-random-secret-key-in-production",
    "changeme",
    "secret",
}


class Settings(BaseSettings):
    model_config = SettingsConfigDict(
        env_file=(str(BACKEND_DIR / ".env"), str(BACKEND_DIR.parent / ".env")),
        env_file_encoding="utf-8",
        extra="ignore",
    )

    APP_NAME: str = "AIVerse – AI Model Research & Evaluation Lab"
    APP_ENV: str = "development"  # development | staging | production | test
    DEBUG: bool = False
    API_PREFIX: str = "/api/v1"
    CORS_ORIGINS: str = "http://localhost:3000,http://127.0.0.1:3000"

    SECRET_KEY: str = "aiverse-dev-secret-key-change-in-production-9f8e7d6c"
    ENCRYPTION_KEY: str = ""
    ACCESS_TOKEN_EXPIRE_MINUTES: int = 720

    DATABASE_URL: str = f"sqlite:///{(DATA_DIR / 'aiverse.db').as_posix()}"
    REDIS_URL: str = "" if IS_VERCEL else "redis://localhost:6379/0"

    @field_validator("DATABASE_URL", mode="before")
    @classmethod
    def _normalize_database_url(cls, value: str) -> str:
        if not isinstance(value, str):
            return value
        url = value.strip()
        if url.startswith("postgres://"):
            return "postgresql+psycopg://" + url[len("postgres://"):]
        if url.startswith("postgresql://") and "+psycopg" not in url and "+asyncpg" not in url:
            return "postgresql+psycopg://" + url[len("postgresql://"):]
        return url

    # Rate limiting (requests per 60s window)
    RATE_LIMIT_ENABLED: bool = True
    RATE_LIMIT_AUTH_PER_MIN: int = 15
    RATE_LIMIT_LLM_PER_MIN: int = 30
    RATE_LIMIT_API_PER_MIN: int = 180

    # Global fallback env provider keys (used ONLY by server admin / single-tenant env, never exposed to other orgs unless allowed)
    ALLOW_GLOBAL_ENV_KEYS_FOR_ALL_ORGS: bool = False
    GEMINI_API_KEY: str = ""
    GROQ_API_KEY: str = ""
    OPENROUTER_API_KEY: str = ""
    OPENAI_API_KEY: str = ""
    HUGGINGFACE_API_TOKEN: str = ""
    LOCAL_HF_MODEL_ID: str = ""

    # Optional production bootstrap admin (only used if DB has zero users)
    BOOTSTRAP_ADMIN_EMAIL: str = ""
    BOOTSTRAP_ADMIN_PASSWORD: str = ""
    BOOTSTRAP_ADMIN_NAME: str = "Platform Administrator"

    ENABLE_DEMO_MODE: bool = False
    SEED_DEMO_DATA: bool = False

    MLFLOW_TRACKING_URI: str = ""
    MLFLOW_EXPERIMENT_NAME: str = "AIVerse-Research"

    UPLOAD_DIR: str = str(DATA_DIR / "uploads")
    REPORT_DIR: str = str(DATA_DIR / "reports")
    MAX_UPLOAD_MB: int = 15

    @property
    def is_production(self) -> bool:
        return self.APP_ENV.lower() in {"production", "prod"}

    @property
    def cors_origins_list(self) -> List[str]:
        origins = [o.strip().rstrip("/") for o in self.CORS_ORIGINS.split(",") if o.strip()]
        if self.is_production and "*" in origins:
            raise ValueError("CORS_ORIGINS must not contain '*' in production.")
        return origins

    @property
    def is_sqlite(self) -> bool:
        return self.DATABASE_URL.startswith("sqlite")

    def validate_production_security(self) -> None:
        if not self.is_production:
            return
        if not self.SECRET_KEY or self.SECRET_KEY in _INSECURE_DEFAULTS or len(self.SECRET_KEY) < 32:
            raise RuntimeError(
                "PRODUCTION SECURITY ERROR: SECRET_KEY must be set to a random string of at least 32 characters."
            )
        if not self.ENCRYPTION_KEY:
            raise RuntimeError(
                "PRODUCTION SECURITY ERROR: ENCRYPTION_KEY (Fernet 32-byte url-safe base64) must be set in production."
            )
        if self.is_sqlite:
            logger.warning("Running production mode with SQLite; PostgreSQL is strongly recommended.")
        if self.ENABLE_DEMO_MODE or self.SEED_DEMO_DATA:
            raise RuntimeError(
                "PRODUCTION SECURITY ERROR: ENABLE_DEMO_MODE and SEED_DEMO_DATA must be false in production."
            )
        if self.DEBUG:
            logger.warning("DEBUG=true is not recommended when APP_ENV=production.")

    def ensure_dirs(self) -> None:
        DATA_DIR.mkdir(parents=True, exist_ok=True)
        Path(self.UPLOAD_DIR).mkdir(parents=True, exist_ok=True)
        Path(self.REPORT_DIR).mkdir(parents=True, exist_ok=True)
        if self.is_sqlite:
            db_path_str = self.DATABASE_URL.replace("sqlite:///", "", 1)
            if db_path_str and db_path_str != ":memory:":
                db_path = Path(db_path_str)
                if not db_path.is_absolute():
                    db_path = BACKEND_DIR / db_path
                db_path.parent.mkdir(parents=True, exist_ok=True)


@lru_cache
def get_settings() -> Settings:
    settings = Settings()
    settings.ensure_dirs()
    return settings
