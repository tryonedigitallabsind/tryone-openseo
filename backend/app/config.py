"""Environment-based settings. Every variable is prefixed OPENSEO_."""

from functools import lru_cache

from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_prefix="OPENSEO_", env_file=".env", extra="ignore")

    database_url: str = "sqlite:///./openseo.db"
    # Optional bearer token. Set it before exposing the app beyond your own computer.
    api_token: str = ""
    allowed_hosts: str = "localhost,127.0.0.1,testserver"
    cors_origins: str = ""
    allowed_ports: str = "80,443"
    # DANGEROUS, for local testing only: exact "host:port" pairs exempt from private-address blocking.
    allow_private_targets: str = ""
    max_pages_limit: int = 2000
    max_depth_limit: int = 20
    max_concurrency_limit: int = 8
    max_concurrent_jobs: int = 2
    max_response_bytes: int = 3 * 1024 * 1024
    min_delay_ms: int = 200
    rate_limit_per_minute: int = 20
    frontend_dist: str = "../frontend/dist"

    @staticmethod
    def _csv(value: str) -> list[str]:
        return [v.strip() for v in value.split(",") if v.strip()]

    @property
    def hosts(self) -> list[str]:
        return self._csv(self.allowed_hosts)

    @property
    def origins(self) -> list[str]:
        return self._csv(self.cors_origins)

    @property
    def ports(self) -> set[int]:
        return {int(p) for p in self._csv(self.allowed_ports)}

    @property
    def private_targets(self) -> set[str]:
        return set(self._csv(self.allow_private_targets))


@lru_cache
def get_settings() -> Settings:
    return Settings()
