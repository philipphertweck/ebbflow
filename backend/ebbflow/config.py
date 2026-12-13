from functools import lru_cache

from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_prefix="EBBFLOW_")

    database_url: str = "postgresql+psycopg://ebbflow:ebbflow@127.0.0.1:5442/ebbflow"
    enable_demo_connector: bool = False
    fints_product_id: str | None = None
    sync_approval_timeout_seconds: float = 300
    sync_poll_interval_seconds: float = 2


@lru_cache
def get_settings() -> Settings:
    return Settings()
