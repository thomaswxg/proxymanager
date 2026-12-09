from functools import lru_cache
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=".env", env_file_encoding="utf-8", extra="ignore")

    app_name: str = "ProxyManager"
    environment: str = "local"
    api_prefix: str = "/api/v1"

    database_url: str = "sqlite:///./proxymanager.db"
    secret_key: str = "dev-only-change-me-please-32bytes-minimum"
    access_token_expire_minutes: int = 720
    encryption_key: str = "dev-only-encryption-key-change-me"

    cors_origins: str = "http://localhost:5173,http://127.0.0.1:5173"

    # Fetcher safety limits
    fetch_timeout_seconds: float = 15.0
    fetch_max_bytes: int = 5 * 1024 * 1024
    fetch_max_redirects: int = 3
    fetch_allow_private_hosts: bool = False

    # Panel safety
    panel_allow_private_hosts: bool = True  # panels are usually private; still requires explicit registration
    panel_default_timeout_seconds: float = 15.0

    # Billing mock provider
    mock_payment_secret: str = "dev-mock-payment-secret"

    @property
    def cors_origin_list(self) -> list[str]:
        return [o.strip() for o in self.cors_origins.split(",") if o.strip()]


@lru_cache
def get_settings() -> Settings:
    return Settings()


settings = get_settings()
