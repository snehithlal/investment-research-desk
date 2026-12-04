import pytest

from research_desk import db


@pytest.fixture(autouse=True)
def isolated_home(tmp_path, monkeypatch):
    """Every test gets its own database; the real one is never touched."""
    monkeypatch.setenv("RESEARCH_DESK_HOME", str(tmp_path))
    for key in ("SUPABASE_URL", "SUPABASE_SECRET_KEY", "LLM_PROVIDER", "GEMINI_API_KEY", "GEMINI_MODEL", "ANTHROPIC_API_KEY"):
        monkeypatch.delenv(key, raising=False)
    db.migrate()
    return tmp_path
