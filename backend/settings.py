from pydantic import Field
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    app_name: str = "QueueLess API"
    app_version: str = "0.1.0"
    environment: str = "development"
    debug: bool = True
    api_prefix: str = "/api/v1"

    database_url: str
    test_database_url: str | None = None

    # Business email verification
    email_verification_expire_minutes: int = 30
    email_verification_resend_cooldown_seconds: int = 60

    # Customer email verification
    customer_email_verification_expire_minutes: int = Field(
        default=15,
        gt=0,
    )
    customer_email_verification_resend_cooldown_seconds: int = Field(
        default=60,
        gt=0,
    )

    frontend_url: str = "http://localhost:3000"

    # AWS SES
    aws_region: str | None = None
    aws_access_key_id: str | None = None
    aws_secret_access_key: str | None = None
    ses_sender_email: str | None = None

    # JWT authentication
    jwt_secret_key: str = Field(min_length=32)
    jwt_algorithm: str = "HS256"
    access_token_expire_minutes: int = Field(default=15, gt=0)
    refresh_token_expire_days: int = Field(default=7, gt=0)

    # Customer authentication
    customer_refresh_token_expire_days: int = Field(
        default=30,
        gt=0,
    )

        # Automatic queue-session generation
    session_scheduler_enabled: bool = True
    session_scheduler_interval_seconds: int = Field(
        default=60,
        gt=0,
    )
    session_scheduler_horizon_days: int = Field(
        default=7,
        gt=0,
    )
        # Real-time queue updates
    queue_realtime_enabled: bool = True

    # Password reset
    password_reset_expire_minutes: int = Field(
        default=30,
        gt=0,
    )

    password_reset_resend_cooldown_seconds: int = Field(
        default=60,
        gt=0,
    )
        
    model_config = SettingsConfigDict(
        env_file=".env",
        env_file_encoding="utf-8",
        case_sensitive=False,
        extra="ignore",
    )


settings = Settings()