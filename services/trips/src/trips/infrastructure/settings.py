"""Configuration from environment variables (prefix ``TRIPS_``), with local-dev defaults."""

from pydantic import Field
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_prefix="TRIPS_", env_file=".env", extra="ignore")

    database_url: str = "postgresql+asyncpg://trips:trips@localhost:5432/getdrove"
    routing_url: str = "http://localhost:8003"
    payments_url: str = "http://localhost:8004"
    accounts_url: str = "http://localhost:8001"
    redis_url: str = "redis://localhost:6379/0"
    # Local development only. Production sets TRIPS_SHARE_SECRET, and its compose file
    # refuses to start without it.
    share_secret: str = Field(
        default="dev-only-share-secret-not-for-production",
        min_length=32,
    )
    public_url: str = "http://localhost"


def get_settings() -> Settings:
    return Settings()
