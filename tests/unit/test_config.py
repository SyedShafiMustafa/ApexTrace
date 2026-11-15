import pytest
from pydantic import ValidationError

from apextrace.core.config import Settings


def test_settings_have_expected_defaults() -> None:
    settings = Settings(_env_file=None)
    assert settings.app_name == "ApexTrace"
    assert settings.api_v1_prefix == "/api/v1"


def test_cors_defaults_are_the_explicit_deployment_origins() -> None:
    settings = Settings(_env_file=None)

    assert settings.cors_allow_origins == [
        "https://apextrace-omega.vercel.app",
        "http://localhost:5173",
        "http://127.0.0.1:5173",
    ]


def test_cors_origins_are_environment_configurable(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv(
        "CORS_ALLOW_ORIGINS",
        '["https://preview.example","http://localhost:4173"]',
    )

    settings = Settings(_env_file=None)

    assert settings.cors_allow_origins == [
        "https://preview.example",
        "http://localhost:4173",
    ]


@pytest.mark.parametrize("value", ['["*"]', '["https://*.example.com"]'])
def test_cors_wildcards_are_rejected(
    monkeypatch: pytest.MonkeyPatch, value: str
) -> None:
    monkeypatch.setenv("CORS_ALLOW_ORIGINS", value)

    with pytest.raises(ValidationError):
        Settings(_env_file=None)


def test_cors_origins_are_canonicalised() -> None:
    settings = Settings(
        _env_file=None,
        cors_allow_origins=["https://apextrace-omega.vercel.app/", "HTTPS://EXAMPLE.COM"],
    )

    assert settings.cors_allow_origins == [
        "https://apextrace-omega.vercel.app",
        "https://example.com",
    ]


@pytest.mark.parametrize(
    "origin",
    ["apextrace.example", "https://example.com/api", "https://example.com?x=1", "null"],
)
def test_malformed_cors_origins_are_rejected(origin: str) -> None:
    with pytest.raises(ValidationError):
        Settings(_env_file=None, cors_allow_origins=[origin])
