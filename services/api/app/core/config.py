from functools import lru_cache
from pydantic import Field, field_validator
from pydantic_settings import BaseSettings, SettingsConfigDict

class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=".env", env_prefix="MCQ_", extra="ignore", case_sensitive=False)
    app_name: str = "MCQ Exam Platform"
    environment: str = "development"
    debug: bool = False
    api_v1_prefix: str = "/api/v1"
    secret_key: str = Field("development-secret-key-change-me-123456", min_length=32)
    access_token_expire_minutes: int = 15
    refresh_token_expire_days: int = 7
    password_reset_expire_minutes: int = 30
    max_login_attempts: int = 5
    account_lock_minutes: int = 15
    login_rate_limit_attempts: int = 20
    login_rate_limit_window_minutes: int = 15
    bulk_import_max_bytes: int = 5_242_880
    frontend_student_url: str = "http://localhost:5174"
    media_storage_path: str = "storage/media"
    media_max_bytes: int = 5_242_880
    media_max_dimension: int = 5000
    media_allowed_types: list[str] = ["image/jpeg", "image/png", "image/webp"]
    attempt_expiry_scan_seconds: int = 15
    redis_url: str = "redis://localhost:6379/0"
    force_https: bool = False
    max_request_bytes: int = 10_485_760
    sentry_dsn: str | None = None
    log_level: str = "INFO"
    service_name: str = "mcq-api"
    run_embedded_worker: bool = True
    database_url: str = "mysql+aiomysql://mcq_user:mcq_password@localhost:3306/mcq_exam?charset=utf8mb4"
    cors_origins: list[str] = ["http://localhost:5173", "http://localhost:5174"]

    @field_validator("cors_origins", mode="before")
    @classmethod
    def parse_origins(cls, value):
        if isinstance(value, str) and not value.startswith("["):
            return [item.strip() for item in value.split(",")]
        return value

@lru_cache
def get_settings() -> Settings:
    return Settings()

settings = get_settings()
