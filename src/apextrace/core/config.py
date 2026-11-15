from functools import lru_cache
from pathlib import Path
from urllib.parse import urlsplit

from pydantic import field_validator
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    app_name: str = "ApexTrace"
    app_version: str = "0.1.0"
    app_env: str = "development"
    api_v1_prefix: str = "/api/v1"
    database_url: str = "sqlite:///./data/metadata.sqlite3"
    telemetry_data_dir: Path = Path("./data/telemetry")
    fastf1_cache_dir: Path = Path("./data/fastf1_cache")
    log_level: str = "INFO"
    #: Browser origins allowed to call the read-only API. No wildcard is used;
    #: override with CORS_ALLOW_ORIGINS='["https://example.com"]'. The value is
    #: validated at startup so a wildcard cannot be enabled accidentally.
    cors_allow_origins: list[str] = [
        "https://apextrace-omega.vercel.app",
        "http://localhost:5173",
        "http://127.0.0.1:5173",
    ]

    model_config = SettingsConfigDict(env_file=".env", extra="ignore")

    @field_validator("cors_allow_origins")
    @classmethod
    def _validate_cors_origins(cls, origins: list[str]) -> list[str]:
        """Reject wildcards and malformed origins, then canonicalise them.

        Browsers send an origin as ``scheme://host[:port]`` with no path or
        trailing slash. Accepting a trailing slash would silently fail to match,
        so it is removed here. A wildcard is rejected rather than ignored: the
        API is public and unauthenticated, and an explicit origin list is the
        deployment contract.
        """

        canonical: list[str] = []
        for raw in origins:
            origin = raw.strip()
            if not origin:
                raise ValueError("CORS origins must not be empty")
            if origin == "*" or "*" in origin:
                raise ValueError("CORS origins must be explicit; wildcards are not allowed")

            parsed = urlsplit(origin)
            if parsed.scheme not in {"http", "https"} or not parsed.netloc:
                raise ValueError(f"CORS origin must be an absolute http(s) origin: {raw!r}")
            if parsed.path not in ("", "/") or parsed.query or parsed.fragment:
                raise ValueError(f"CORS origin must not contain a path, query or fragment: {raw!r}")
            if parsed.username is not None or parsed.password is not None:
                raise ValueError(f"CORS origin must not contain credentials: {raw!r}")

            value = f"{parsed.scheme}://{parsed.netloc.lower()}"
            if value not in canonical:
                canonical.append(value)

        return canonical


@lru_cache
def get_settings() -> Settings:
    return Settings()
