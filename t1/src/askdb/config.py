"""Typed settings, read from environment variables or a local .env file.

Settings are split by trust level so that agent code can load what it needs without ever
holding the Supabase secret key or the other roles' connection strings.
"""

from pydantic import Field, SecretStr
from pydantic_settings import BaseSettings, SettingsConfigDict


class _Settings(BaseSettings):
    # hide_input_in_errors keeps secret values out of validation error messages.
    model_config = SettingsConfigDict(env_file=".env", extra="ignore", hide_input_in_errors=True)


class QuerySettings(_Settings):
    """Reading business data as ai_reader."""

    db_url_ai_reader: SecretStr
    max_rows: int = Field(default=200, gt=0)
    query_timeout_ms: int = Field(default=10_000, gt=0)


class AgentSettings(_Settings):
    """The language model and its limits."""

    gemini_api_key: SecretStr
    gemini_model: str = Field(min_length=1)
    max_agent_steps: int = Field(default=8, gt=0)


class AppSettings(_Settings):
    """Login, chats and logs."""

    supabase_url: str
    supabase_publishable_key: SecretStr
    db_url_app_server: SecretStr
    daily_question_limit: int = Field(default=50, gt=0)
    require_admin_mfa: bool = False


class AdminSettings(_Settings):
    """Admin service only."""

    supabase_url: str
    supabase_secret_key: SecretStr
    db_url_admin_service: SecretStr
