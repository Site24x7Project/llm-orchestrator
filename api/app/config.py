# api/app/config.py
from pydantic import BaseSettings, Field, AnyHttpUrl, PostgresDsn
from typing import Optional
import os

class Settings(BaseSettings):
    # App
    APP_NAME: str = "llm-orchestrator"
    ENV: str = "development"
    DEBUG: bool = True

    # Server / FastAPI
    HOST: str = "0.0.0.0"
    PORT: int = 8000

    # Database connection
    # Default to SQLite file for local dev
    DATABASE_URL: str = Field(
        "sqlite+aiosqlite:///./data/llm_orchestrator.db",
        description="Async SQLAlchemy URL. Use Postgres in production.",
    )

    # Redis
    REDIS_URL: str = Field(
        "redis://redis:6379/0",
        description="Redis connection URL. [POTENTIAL HALLUCINATION]: default assumes docker-compose service name 'redis'."
    )
    REDIS_QUEUE_NAME: str = Field("workflow:queue", description="Redis list name for the workflow queue.")
    REDIS_DLQ_NAME: str = Field("workflow:dlq", description="Redis dead-letter queue name.")

    # JWT / Auth
    JWT_SECRET: str = Field(os.getenv("JWT_SECRET", "change_me"), description="HMAC secret for JWT signing. Change in production.")
    JWT_ALGORITHM: str = "HS256"
    JWT_EXP_SECONDS: int = 3600  # 1 hour

    # Rate limiting
    TOKEN_BUCKET_CAPACITY: int = 2
    TOKEN_BUCKET_FILL_RATE_per_sec: float = 2 / 3600.0  # refill to 2 tokens per hour
    HARD_QUOTA_PER_HOUR: int = 10

    # Worker / step defaults
    STEP_EXECUTION_TIMEOUT_SEC: int = 30
    STEP_MAX_RETRIES: int = 3
    WORKER_POLL_INTERVAL_SEC: float = 1.0

    # Prometheus / metrics
    PROMETHEUS_METRICS_PATH: str = "/metrics"

    # Security / Cookies
    ACCESS_COOKIE_NAME: str = "access_token"
    ACCESS_COOKIE_HTTPONLY: bool = True
    ACCESS_COOKIE_SAMESITE: str = "lax"

    # Misc
    LOG_LEVEL: str = "INFO"

    class Config:
        env_file = ".env"
        env_file_encoding = "utf-8"


settings = Settings()
