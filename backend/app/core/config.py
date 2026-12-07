from functools import lru_cache

from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=".env", extra="ignore")

    app_name: str = "University Event Manager API"
    database_url: str = "sqlite:///./event_manager.db"

    secret_key: str
    jwt_algorithm: str = "HS256"
    access_token_expire_minutes: int = 60 * 24

    cors_origins: list[str] = ["http://localhost:5173"]
    university_timezone: str = "Asia/Tashkent"

    # Database connections. The pool is sized for FastAPI's 40 worker threads. A request that
    # cannot get a connection or a SQLite write lock in time gets a 503 instead of hanging.
    db_pool_size: int = 20
    db_max_overflow: int = 20
    db_pool_timeout: float = 10.0
    db_busy_timeout_ms: int = 10_000

    # Fill an empty database with demo users and events on startup (local development).
    seed_demo_data: bool = False


@lru_cache
def get_settings() -> Settings:
    return Settings()


settings = get_settings()
