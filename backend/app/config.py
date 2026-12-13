from functools import lru_cache
from pydantic_settings import BaseSettings, SettingsConfigDict

class Settings(BaseSettings):
    app_name: str = "FinTrack API"
    environment: str = "development"
    secret_key: str = "change-this-development-secret"
    database_url: str = "sqlite:///./fintrack.db"
    access_token_expire_minutes: int = 30
    refresh_token_expire_days: int = 30
    redis_url: str | None = None
    openai_api_key: str | None = None
    openai_model: str = "gpt-4.1-mini"
    google_client_id: str | None = None
    fcm_server_key: str | None = None
    fcm_project_id: str | None = None
    fcm_service_account_json: str | None = None
    smtp_host: str | None = None
    smtp_port: int = 587
    smtp_user: str | None = None
    smtp_password: str | None = None
    email_from: str = "no-reply@fintrack.local"
    model_config = SettingsConfigDict(env_file=".env", extra="ignore")

@lru_cache
def get_settings() -> Settings:
    return Settings()
