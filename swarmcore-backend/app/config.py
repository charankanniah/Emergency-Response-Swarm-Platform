from functools import lru_cache
from pydantic import field_validator
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    """Application settings loaded from environment variables."""

    model_config = SettingsConfigDict(env_file=".env", env_file_encoding="utf-8", extra="ignore")

    APP_NAME: str = "SwarmCore API"
    API_PREFIX: str = "/api/v1"
    DATABASE_URL: str = "sqlite:///./swarmcore.db"
    SECRET_KEY: str = "dev-only-change-me-in-production-use-32-plus-chars"
    ACCESS_TOKEN_MINUTES: int = 30
    REFRESH_TOKEN_DAYS: int = 7
    FRONTEND_URL: str = "http://localhost:5173"

    LLM_PROVIDER: str = "rules"  # gemini | anthropic | rules
    LLM_API_KEY: str = ""
    LLM_MODEL: str = ""

    SIMULATE_FLEET: bool = True
    AGENT_INTERVAL_SECONDS: int = 30
    DEFAULT_CENTER_LAT: float = 13.0827
    DEFAULT_CENTER_LON: float = 80.2707
    SEED_ON_STARTUP: bool = True
    ENABLE_SCHEDULER: bool = True
    HAZARD_UNSAFE_THRESHOLD: int = 65

    @field_validator("DATABASE_URL", mode="before")
    @classmethod
    def normalize_database_url(cls, value: str) -> str:
        """Normalize postgres:// URLs to postgresql+psycopg:// or postgresql:// for SQLAlchemy 2."""
        if not value:
            return "sqlite:///./swarmcore.db"
        if value.startswith("postgres://"):
            value = "postgresql://" + value[len("postgres://"):]
        if value.startswith("postgresql://") and "+psycopg" not in value:
            value = "postgresql+psycopg://" + value[len("postgresql://"):]
        return value

    @property
    def cors_origins(self) -> list[str]:
        origins = [o.strip().rstrip("/") for o in self.FRONTEND_URL.split(",") if o.strip()]
        if "http://localhost:5173" in origins and "http://127.0.0.1:5173" not in origins:
            origins.append("http://127.0.0.1:5173")
        if "http://127.0.0.1:5173" in origins and "http://localhost:5173" not in origins:
            origins.append("http://localhost:5173")
        return origins or ["http://localhost:5173", "http://127.0.0.1:5173"]


@lru_cache
def get_settings() -> Settings:
    return Settings()
