import pytest
from pydantic import SecretStr, ValidationError

from stoa_keep.core.config import Settings, get_settings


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


def test_email_needs_both_key_and_sender():
    assert not Settings().sends_email
    key = SecretStr("email-secret-value")
    settings = Settings(email_api_key=key, email_sender_address="sender@example.com")
    assert settings.sends_email
    assert "email-secret-value" not in repr(settings)
    with pytest.raises(ValidationError):
        Settings(email_api_key=key, email_sender_address="")
    with pytest.raises(ValidationError):
        Settings(email_api_key=SecretStr(""), email_sender_address="sender@example.com")


@pytest.mark.parametrize("key", ["ab+/" * 10 + "abc=", " " + "ab-_" * 10 + "abc=\n"])
def test_message_encryption_key_accepts_both_base64_styles(key):
    settings = Settings(message_encryption_key=SecretStr(key))
    assert settings.message_encryption_key.get_secret_value() == "ab-_" * 10 + "abc="
    assert "ab-_" not in repr(settings)


def test_empty_message_encryption_key_means_no_encryption():
    assert Settings(message_encryption_key=SecretStr(" ")).message_encryption_key is None


def test_broken_message_encryption_key_is_refused_without_showing_it():
    with pytest.raises(ValidationError, match="STOA_MESSAGE_ENCRYPTION_KEY") as caught:
        Settings(message_encryption_key=SecretStr("khoa-chep-thieu"))
    assert "khoa-chep-thieu" not in str(caught.value)


def test_google_needs_both_id_and_secret():
    assert not Settings().allows_google_sign_in
    secret = SecretStr("google-secret-value")
    assert Settings(google_client_id="id", google_client_secret=secret).allows_google_sign_in
    with pytest.raises(ValidationError):
        Settings(google_client_id="id", google_client_secret=SecretStr(""))
    with pytest.raises(ValidationError):
        Settings(google_client_id="", google_client_secret=secret)


@pytest.fixture
def staging_environment(monkeypatch):
    monkeypatch.setenv("STOA_ENV", "staging")
    monkeypatch.setenv("STOA_SECRET_KEY", "khoa-chi-dung-trong-test")
    monkeypatch.setenv("STOA_DATABASE_URL", "postgresql://user:password@db.example.com/stoa")
    monkeypatch.setenv("STOA_ALLOWED_HOSTS", "stoa.example.com")
    monkeypatch.setitem(Settings.model_config, "env_file", None)


@pytest.mark.parametrize("name", ["development", "develop", "staging", "production"])
def test_four_environments_are_accepted(name):
    assert Settings(env=name).env == name


def test_unknown_environment_is_rejected():
    with pytest.raises(ValidationError):
        Settings(env="prod")


def test_server_starts_when_every_required_value_is_set(staging_environment):
    assert get_settings().env == "staging"


@pytest.mark.parametrize("variable", ["STOA_SECRET_KEY", "STOA_DATABASE_URL", "STOA_ALLOWED_HOSTS"])
@pytest.mark.parametrize("is_empty", [True, False])
def test_server_refuses_to_start_without_required_value(
    staging_environment, monkeypatch, variable, is_empty
):
    if is_empty:
        monkeypatch.setenv(variable, "")
    else:
        monkeypatch.delenv(variable)
    with pytest.raises(RuntimeError, match=variable):
        get_settings()


def test_server_refuses_the_sample_secret_key(staging_environment, monkeypatch):
    monkeypatch.setenv("STOA_SECRET_KEY", "change-me")
    with pytest.raises(RuntimeError, match="STOA_SECRET_KEY"):
        get_settings()


@pytest.mark.parametrize("scheme", ["postgresql", "postgres", "postgresql+psycopg"])
def test_database_url_from_hosting_provider_uses_the_installed_driver(scheme):
    settings = Settings(database_url=SecretStr(f"{scheme}://user:password@host/stoa"))
    url = settings.database_url.get_secret_value()
    assert url == "postgresql+psycopg://user:password@host/stoa"


def test_database_password_and_sentry_dsn_not_leaked_in_repr():
    settings = Settings(
        database_url=SecretStr("postgresql://user:database-password@host/stoa"),
        sentry_dsn=SecretStr("https://sentry-key@sentry.example.com/1"),
    )
    assert "database-password" not in repr(settings)
    assert "sentry-key" not in repr(settings)


def test_configuration_error_does_not_show_the_rejected_value():
    with pytest.raises(ValidationError) as caught:
        Settings(env="gia-tri-dan-nham-vao-day")
    assert "gia-tri-dan-nham-vao-day" not in str(caught.value)


def test_feature_flag_reads_prefixed_variable(monkeypatch):
    class SettingsWithFlag(Settings):
        feature_weekly_report: bool = True

    monkeypatch.setenv("STOA_FEATURE_WEEKLY_REPORT", "false")
    assert SettingsWithFlag().feature_weekly_report is False
