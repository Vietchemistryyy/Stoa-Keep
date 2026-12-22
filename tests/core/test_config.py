import pytest
from pydantic import SecretStr, ValidationError

from stoa_keep.core.config import Settings


def test_secret_not_leaked_in_repr():
    settings = Settings(secret_key=SecretStr("super-secret-value"))
    assert "super-secret-value" not in repr(settings)


def test_ai_api_key_not_leaked_in_repr():
    settings = Settings(ai_api_key=SecretStr("ai-secret-value"))
    assert "ai-secret-value" not in repr(settings)


def test_timezone_must_be_iana_name():
    assert Settings(timezone="America/New_York").timezone == "America/New_York"
    with pytest.raises(ValidationError):
        Settings(timezone="Hanoi/Nowhere")


def test_day_start_hour_must_be_between_zero_and_twenty_three():
    assert Settings().day_start_hour == 4
    with pytest.raises(ValidationError):
        Settings(day_start_hour=24)


def test_signup_is_closed_by_default_only_in_production():
    assert Settings(env="development", signup_enabled=None).allows_signup
    assert not Settings(env="production", signup_enabled=None).allows_signup
    assert Settings(env="production", signup_enabled=True).allows_signup
