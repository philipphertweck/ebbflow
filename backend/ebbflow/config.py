import json
from functools import lru_cache
from typing import Annotated, Any

from pydantic import field_validator
from pydantic_settings import BaseSettings, NoDecode, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_prefix="EBBFLOW_")

    database_url: str = "postgresql+psycopg://ebbflow:ebbflow@127.0.0.1:5442/ebbflow"
    enable_demo_connector: bool = False
    fints_product_id: str | None = None
    sync_approval_timeout_seconds: float = 300
    sync_poll_interval_seconds: float = 2
    cookie_secure: bool = False  # true behind HTTPS; the local default is plain HTTP
    # Host names (no port) the API answers to; blocks DNS rebinding. Env: comma-separated or JSON.
    allowed_hosts: Annotated[list[str], NoDecode] = ["localhost", "127.0.0.1", "backend"]

    @field_validator("allowed_hosts", mode="before")
    @classmethod
    def _split_hosts(cls, v: Any) -> Any:
        if isinstance(v, str):
            v = v.strip()
            return (
                json.loads(v)
                if v.startswith("[")
                else [h.strip() for h in v.split(",") if h.strip()]
            )
        return v


@lru_cache
def get_settings() -> Settings:
    return Settings()
