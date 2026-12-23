from concurrent.futures import ThreadPoolExecutor
from datetime import UTC, datetime, timedelta

import pytest
from sqlmodel import Session, select

from stoa_keep.core.login_attempts import (
    LoginAttemptCounter,
    TooManyLoginAttemptsError,
    create_device_token,
    forget_login_attempts,
    register_login_attempt,
)

NOW = datetime(2026, 12, 23, 12, 0, tzinfo=UTC)
EMAIL = "viet@example.com"


def try_from_new_devices(session, count, now=NOW):
    """Mỗi lần thử đến từ một IP khác nhau."""
    for number in range(count):
        register_login_attempt(session, f"203.0.113.{number}", EMAIL, None, now=now)


def test_one_ip_gets_five_attempts_across_different_emails(db_session):
    for number in range(5):
        register_login_attempt(db_session, "1.2.3.4", f"user{number}@example.com", None, now=NOW)
    with pytest.raises(TooManyLoginAttemptsError):
        register_login_attempt(db_session, "1.2.3.4", "another@example.com", None, now=NOW)
    register_login_attempt(db_session, "5.6.7.8", "another@example.com", None, now=NOW)


def test_one_email_gets_ten_attempts_however_it_is_typed(db_session):
    try_from_new_devices(db_session, 10)
    with pytest.raises(TooManyLoginAttemptsError):
        register_login_attempt(db_session, "5.6.7.8", " Viet@Example.com ", None, now=NOW)


def test_one_ip_alone_cannot_block_an_account(db_session):
    for number in range(20):
        if number < 5:
            register_login_attempt(db_session, "1.2.3.4", EMAIL, None, now=NOW)
        else:
            with pytest.raises(TooManyLoginAttemptsError):
                register_login_attempt(db_session, "1.2.3.4", EMAIL, None, now=NOW)
    register_login_attempt(db_session, "5.6.7.8", EMAIL, None, now=NOW)


def test_trying_while_blocked_does_not_extend_the_wait(db_session):
    try_from_new_devices(db_session, 10)
    with pytest.raises(TooManyLoginAttemptsError):
        register_login_attempt(
            db_session, "5.6.7.8", EMAIL, None, now=NOW + timedelta(minutes=14, seconds=59)
        )
    register_login_attempt(db_session, "5.6.7.8", EMAIL, None, now=NOW + timedelta(minutes=15))


def test_known_device_has_its_own_five_attempts(db_session):
    token = create_device_token(EMAIL)
    try_from_new_devices(db_session, 10)
    for number in range(5):
        register_login_attempt(db_session, f"198.51.100.{number}", EMAIL, token, now=NOW)
    with pytest.raises(TooManyLoginAttemptsError):
        register_login_attempt(db_session, "198.51.100.9", EMAIL, token, now=NOW)


@pytest.mark.parametrize("token", ["forged", "giả", create_device_token("other@example.com")])
def test_token_of_another_account_or_forged_token_is_a_new_device(db_session, token):
    try_from_new_devices(db_session, 10)
    with pytest.raises(TooManyLoginAttemptsError):
        register_login_attempt(db_session, "5.6.7.8", EMAIL, token, now=NOW)


def test_correct_password_clears_the_counters(db_session):
    for _ in range(3):
        for _ in range(5):
            register_login_attempt(db_session, "1.2.3.4", EMAIL, None, now=NOW)
        forget_login_attempts(db_session, "1.2.3.4", EMAIL, None)
    assert db_session.exec(select(LoginAttemptCounter)).all() == []


def test_expired_counters_are_removed(db_session):
    try_from_new_devices(db_session, 5)
    register_login_attempt(
        db_session, "5.6.7.8", "another@example.com", None, now=NOW + timedelta(minutes=15)
    )
    assert len(db_session.exec(select(LoginAttemptCounter)).all()) == 2


def test_simultaneous_attempts_cannot_exceed_the_limit(migrated_database):
    def is_allowed(number: int) -> bool:
        with Session(migrated_database) as session:
            try:
                register_login_attempt(session, f"203.0.113.{number}", EMAIL, None, now=NOW)
            except TooManyLoginAttemptsError:
                return False
        return True

    with ThreadPoolExecutor(max_workers=8) as executor:
        assert sum(executor.map(is_allowed, range(30))) == 10
