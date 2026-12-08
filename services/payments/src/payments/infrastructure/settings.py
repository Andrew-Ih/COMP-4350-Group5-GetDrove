"""Configuration from environment variables (prefix ``PAYMENTS_``), with local-dev defaults."""

from datetime import date

from pydantic import Field, SecretStr, field_validator, model_validator
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(
        env_prefix="PAYMENTS_",
        env_file=".env",
        extra="ignore",
        hide_input_in_errors=True,
    )

    database_url: str = "postgresql+asyncpg://payments:payments@localhost:5432/getdrove"
    redis_url: str = "redis://localhost:6379/0"
    hold_processing_enabled: bool = False
    rate_cents_per_km: int = Field(default=45, ge=0)
    minimum_fare_cents: int = Field(default=200, ge=0)
    no_show_percentage: int = Field(default=100, ge=0, le=100)
    # The current term, for drivers' earnings with period=term (#164). Inclusive dates.
    term_label: str = "Fall term 2026"
    term_starts_on: date = date(2026, 9, 2)
    term_ends_on: date = date(2026, 12, 18)
    # How often the weekly settlement looks for earnings due to be paid out (#165). Payouts
    # are on Mondays; checking hourly pays them out within an hour of midnight.
    settlement_interval_seconds: float = Field(default=3600, gt=0)

    stripe_secret_key: SecretStr | None = None
    stripe_api_base: str = "https://api.stripe.com"

    @field_validator("stripe_secret_key")
    @classmethod
    def require_test_key(cls, value: SecretStr | None) -> SecretStr | None:
        # docker-compose.yml passes an unset key as "", which means "no Stripe" like None:
        # Payments still starts and the card endpoints answer 503 (#193).
        if value is None or not value.get_secret_value():
            return None
        if not value.get_secret_value().startswith("sk_test_"):
            raise ValueError("Only Stripe test secret keys (sk_test_) are supported")
        return value

    @model_validator(mode="after")
    def term_in_order(self) -> "Settings":
        if self.term_ends_on < self.term_starts_on:
            raise ValueError("PAYMENTS_TERM_ENDS_ON is before PAYMENTS_TERM_STARTS_ON")
        return self


def get_settings() -> Settings:
    return Settings()
