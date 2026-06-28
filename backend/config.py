from pydantic_settings import BaseSettings, SettingsConfigDict

class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=".env", extra="ignore")

    database_url: str = "postgresql+asyncpg://postgres:postgres@localhost:5432/fund_mgr"
    deepseek_api_key: str = ""
    deepseek_base_url: str = "https://api.deepseek.com"
    deepseek_model: str = "deepseek-chat"
    cors_origins: list[str] = ["http://localhost:5173"]
    fund_sync_interval_minutes: int = 30
    news_sync_interval_minutes: int = 60
    ocr_use_gpu: bool = False

settings = Settings()
