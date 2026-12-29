import pytest
from pydantic import ValidationError

from askdb.config import AdminSettings, AgentSettings, AppSettings, QuerySettings


@pytest.fixture(autouse=True)
def no_local_settings(monkeypatch, tmp_path):
    """Ignore the developer's own .env file and variables."""
    monkeypatch.chdir(tmp_path)
    for cls in (QuerySettings, AgentSettings, AppSettings, AdminSettings):
        for name in cls.model_fields:
            monkeypatch.delenv(name.upper(), raising=False)


def test_defaults_match_the_specification(monkeypatch):
    for name in ("DB_URL_AI_READER", "GEMINI_API_KEY", "GEMINI_MODEL", "SUPABASE_URL"):
        monkeypatch.setenv(name, "x")
    for name in ("SUPABASE_PUBLISHABLE_KEY", "DB_URL_APP_SERVER"):
        monkeypatch.setenv(name, "x")
    query, agent, app = QuerySettings(), AgentSettings(), AppSettings()
    assert (query.max_rows, query.query_timeout_ms) == (200, 10_000)
    assert agent.max_agent_steps == 8
    assert (app.daily_question_limit, app.require_admin_mfa) == (50, False)


def test_secrets_are_hidden_when_printed(monkeypatch):
    monkeypatch.setenv("DB_URL_AI_READER", "postgresql://ai_reader:hunter2@localhost/db")
    assert "hunter2" not in repr(QuerySettings())
    monkeypatch.setenv("MAX_ROWS", "hunter2")
    with pytest.raises(ValidationError) as caught:
        QuerySettings()
    assert "hunter2" not in str(caught.value)


def test_agent_side_settings_hold_no_privileged_secrets():
    fields = set(QuerySettings.model_fields) | set(AgentSettings.model_fields)
    assert not fields & {"supabase_secret_key", "db_url_app_server", "db_url_admin_service"}
