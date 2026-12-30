import pytest
from pydantic import ValidationError

from app.core.config import Settings, DEFAULT_DEV_SECRET


@pytest.mark.offline
def test_default_dev_settings():
    settings = Settings(DEVELOPMENT=True)
    assert settings.MAMPF_API_SECRET == DEFAULT_DEV_SECRET
    assert settings.MAMPF_API_TOKEN_TTL == 60
    assert settings.MAMPF_API_SKEW == 10


@pytest.mark.offline
def test_valid_custom_secret():
    secret = "a" * 32
    settings = Settings(DEVELOPMENT=True, MAMPF_API_SECRET=secret)
    assert settings.MAMPF_API_SECRET == secret

    prod_settings = Settings(DEVELOPMENT=False, MAMPF_API_SECRET=secret)
    assert prod_settings.MAMPF_API_SECRET == secret


@pytest.mark.offline
def test_valid_comma_separated_secrets():
    secrets = f"{'a' * 32},{'b' * 40}"
    settings = Settings(DEVELOPMENT=False, MAMPF_API_SECRET=secrets)
    assert settings.MAMPF_API_SECRET == secrets


@pytest.mark.offline
def test_short_secret_rejected():
    short_secret = "too-short-secret"
    with pytest.raises(ValidationError, match="at least 32 characters"):
        Settings(DEVELOPMENT=True, MAMPF_API_SECRET=short_secret)


@pytest.mark.offline
def test_comma_separated_with_one_short_secret_rejected():
    secrets = f"{'a' * 32},short_one"
    with pytest.raises(ValidationError, match="at least 32 characters"):
        Settings(DEVELOPMENT=True, MAMPF_API_SECRET=secrets)


@pytest.mark.offline
def test_production_rejects_default_dev_secret():
    with pytest.raises(ValidationError, match="cannot use the default development secret in production"):
        Settings(DEVELOPMENT=False, MAMPF_API_SECRET=DEFAULT_DEV_SECRET)


@pytest.mark.offline
def test_production_rejects_empty_secret():
    with pytest.raises(ValidationError, match="MAMPF_API_SECRET must be set in production"):
        Settings(DEVELOPMENT=False, MAMPF_API_SECRET="")
