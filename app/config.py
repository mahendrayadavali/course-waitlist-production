from functools import lru_cache
from pydantic_settings import BaseSettings, SettingsConfigDict

class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=".env", extra="ignore")
    environment: str = "local"
    database_url: str = "postgresql+psycopg://waitlist:waitlist@localhost:5432/waitlist"
    cognito_issuer: str | None = None
    cognito_audience: str | None = None
    auth_required: bool = True
    log_level: str = "INFO"
    service_name: str = "course-waitlist-api"

@lru_cache
def get_settings() -> Settings:
    return Settings()
