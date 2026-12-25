from pathlib import Path

from pydantic import SecretStr
from pydantic_settings import BaseSettings, SettingsConfigDict

BASE_DIR = Path(__file__).resolve().parent.parent


class Settings(BaseSettings):
    model_config = SettingsConfigDict(
        env_file=BASE_DIR / ".env",
        env_file_encoding="utf-8",
        extra="ignore",
    )
    log_to_file: bool = True

    database_url: str

    redis_url: str

    secret_key: SecretStr
    algorithm: str = "HS256"
    access_token_expire_minutes: int = 30

    reset_token_expire_minutes: int = 60
    mail_server: str = "localhost"
    mail_port: int = 587
    mail_username: str = ""
    mail_password: SecretStr = SecretStr("")
    mail_from: str = "noreply@example.com"
    mail_use_tls: bool = True

    frontend_url: str = "http://localhost:8000"

    # S3 Configuration
    s3_bucket_name: str
    s3_region: str = "eu-north-1"
    s3_access_key_id: SecretStr | None = None
    s3_secret_access_key: SecretStr | None = None
    s3_endpoint_url: str | None = None

    max_uploads_bytes: int = 5 * 1024 * 1024
    max_photos_per_premise: int = 10

    # How long a pending booking (hold) blocks the dates before it expires.
    booking_hold_minutes: int = 15
    # How many unexpired holds one renter may have at the same time.
    max_active_holds: int = 2
    # Extra protection (Redis): booking requests per user per minute.
    booking_rate_limit_per_minute: int = 10
    # Extra protection (Redis): password reset requests in the window, counted
    # separately per IP address and per email address.
    forgot_password_rate_limit: int = 3
    forgot_password_rate_window_seconds: int = 15 * 60

    # Tests and one-off commands (for example migrations) turn the scheduler off.
    scheduler_enabled: bool = True

    # Send the auth cookie only over HTTPS. Must be true in production;
    # false for local development over plain http.
    # TODO Change to True when I will deploy to server only by myself
    cookie_secure: bool = False


settings = Settings()  # type: ignore[call-arg] # Loaded from .env
