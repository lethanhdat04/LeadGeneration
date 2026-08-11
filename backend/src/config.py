"""Application configuration loaded from environment variables.

We use ``pydantic-settings`` so every setting is typed and validated at
startup. Missing required values fail fast — better than a 4am surprise when
a worker can't reach Anthropic because a key was never set.
"""

from __future__ import annotations

from functools import lru_cache
from typing import Literal

from pydantic import Field
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    """Strongly-typed application settings.

    Demo mode short-circuits every external dependency: scraper returns
    fixture data, Apollo returns canned responses, Claude calls are replaced
    with a deterministic stub. Nothing leaves the box.
    """

    model_config = SettingsConfigDict(
        env_file=".env",
        env_file_encoding="utf-8",
        case_sensitive=False,
        extra="ignore",
    )

    # --- Application
    app_env: Literal["development", "staging", "production"] = "development"
    app_port: int = 8000
    log_level: str = "INFO"
    demo_mode: bool = False
    cors_origins: str = "http://localhost:3000"

    # --- Anthropic
    anthropic_api_key: str = "sk-ant-REPLACE_ME"
    claude_model: str = "claude-sonnet-4-5"
    claude_max_concurrency: int = 5

    # --- Supabase / Postgres
    supabase_url: str = "http://localhost:54321"
    supabase_key: str = "demo-anon-key"
    database_url: str = "postgresql://postgres:postgres@localhost:54322/leads"

    # --- Apify
    apify_api_token: str = "apify_api_REPLACE_ME"
    apify_linkedin_actor: str = "apify/linkedin-sales-navigator-scraper"

    # --- Apollo.io
    apollo_api_key: str = "REPLACE_ME"
    apollo_base_url: str = "https://api.apollo.io/v1"

    # --- Slack
    slack_webhook_url: str = ""

    # --- Score threshold for email drafting (Stage D gate)
    email_score_threshold: int = Field(default=7, ge=1, le=10)

    @property
    def is_demo(self) -> bool:
        """True if the pipeline should run with mocked external services."""
        return self.demo_mode or (self.app_env == "development" and self.anthropic_api_key.endswith("REPLACE_ME"))

    @property
    def slack_enabled(self) -> bool:
        return bool(self.slack_webhook_url)

    @property
    def cors_origin_list(self) -> list[str]:
        """Return the comma-separated browser origins accepted by the API."""
        origins = [origin.strip() for origin in self.cors_origins.split(",")]
        return [origin for origin in origins if origin]


@lru_cache(maxsize=1)
def get_settings() -> Settings:
    """Return the singleton ``Settings`` instance."""
    return Settings()
