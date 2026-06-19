import os
import sys
sys.path.insert(0, os.path.join(os.path.dirname(__file__), '..', '..'))

from backend.config import Settings

def test_settings_default_values():
    settings = Settings()
    assert settings.database_url == "postgresql+asyncpg://postgres:postgres@localhost:5432/fund_mgr"
    assert settings.deepseek_base_url == "https://api.deepseek.com"
    assert settings.deepseek_model == "deepseek-chat"
    assert "http://localhost:5173" in settings.cors_origins

def test_settings_load_from_env():
    os.environ["DATABASE_URL"] = "postgresql+asyncpg://test:test@localhost:5432/testdb"
    os.environ["DEEPSEEK_API_KEY"] = "sk-test-key"
    try:
        settings = Settings()
        assert settings.database_url == "postgresql+asyncpg://test:test@localhost:5432/testdb"
        assert settings.deepseek_api_key == "sk-test-key"
    finally:
        del os.environ["DATABASE_URL"]
        del os.environ["DEEPSEEK_API_KEY"]
