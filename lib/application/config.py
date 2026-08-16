from pydantic import Field
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=".env", env_file_encoding="utf-8", extra="ignore")

    database_url: str = Field(default="sqlite+pysqlite:///./messaging_service.db", alias="DATABASE_URL")
    alembic_ini_path: str = Field(default="alembic.ini", alias="ALEMBIC_INI_PATH")
    auth_service_url: str = Field(default="http://auth-service:8000", alias="AUTH_SERVICE_URL")
    tenant_service_url: str = Field(default="http://tenant-service:8000", alias="TENANT_SERVICE_URL")
    internal_service_token: str = Field(default="", alias="INTERNAL_SERVICE_TOKEN")
    redis_url: str = Field(default="", alias="REDIS_URL")
    http_timeout_seconds: float = Field(default=5.0, alias="HTTP_TIMEOUT_SECONDS", gt=0)
    rate_limit_per_minute: int = Field(default=30, alias="RATE_LIMIT_PER_MINUTE", ge=1)
    message_max_length: int = Field(default=4000, alias="MESSAGE_MAX_LENGTH", ge=1)
    relation_access_cache_ttl_seconds: int = Field(default=30, alias="RELATION_ACCESS_CACHE_TTL_SECONDS", ge=0)
