from functools import lru_cache

from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=".env", env_file_encoding="utf-8", extra="ignore")

    database_url: str = "mysql+pymysql://root:@localhost:3306/sjc_lost_found?charset=utf8mb4"

    jwt_secret: str = "dev-only-change-me"
    jwt_expire_minutes: int = 60 * 24 * 7

    frontend_url: str = "http://localhost:5173"
    api_public_url: str = ""
    cors_origins: str = (
        "http://localhost:5173,http://localhost:4173,https://sjc-lost-found.vercel.app"
    )

    upload_dir: str = "uploads"

    smtp_host: str = ""
    smtp_port: int = 587
    smtp_user: str = ""
    smtp_password: str = ""
    smtp_from: str = ""
    smtp_from_name: str = "SJC Campus Lost & Found"
    smtp_use_ssl: bool = False

    otp_ttl_minutes: int = 10
    otp_resend_seconds: int = 60
    otp_max_attempts: int = 5

    match_threshold: int = 60
    match_only_verified: bool = True

    @property
    def cors_list(self) -> list[str]:
        return [o.strip().rstrip("/") for o in self.cors_origins.split(",") if o.strip()]


@lru_cache
def get_settings() -> Settings:
    return Settings()


settings = get_settings()
