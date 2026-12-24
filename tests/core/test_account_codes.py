from datetime import UTC, datetime, timedelta

import pytest

from stoa_keep.core.account_codes import (
    WrongAccountCodeError,
    create_account_code,
    find_recoverable_user,
    reset_password_with_code,
    verify_email_with_code,
)
from stoa_keep.core.clock import as_utc
from stoa_keep.core.sessions import create_session, get_user_for_token
from stoa_keep.core.users import InvalidPasswordError, authenticate

NOW = datetime(2026, 12, 24, 3, 0, tzinfo=UTC)
NEW_PASSWORD = "a-brand-new-password"


@pytest.fixture
def verified_user(db_session, make_user):
    user = make_user("viet@example.com")
    user.email_verified_at = NOW
    db_session.add(user)
    db_session.commit()
    return user


def test_reset_changes_password_and_logs_out_every_device(db_session, verified_user, password):
    verified_user.must_change_password = True
    token = create_session(db_session, verified_user, NOW)
    code = create_account_code(verified_user, "reset-password", NOW)
    reset_password_with_code(db_session, " Viet@Example.com ", code, NEW_PASSWORD, NOW)
    assert get_user_for_token(db_session, token, NOW) is None
    assert authenticate(db_session, verified_user.email, password) is None
    user = authenticate(db_session, verified_user.email, NEW_PASSWORD)
    assert user.must_change_password is False


def test_code_works_once(db_session, verified_user):
    code = create_account_code(verified_user, "reset-password", NOW)
    reset_password_with_code(db_session, verified_user.email, code, NEW_PASSWORD, NOW)
    with pytest.raises(WrongAccountCodeError):
        reset_password_with_code(db_session, verified_user.email, code, "another-password", NOW)


def test_code_can_be_typed_in_capitals_without_dash(db_session, verified_user):
    code = create_account_code(verified_user, "reset-password", NOW).replace("-", " ").upper()
    reset_password_with_code(db_session, verified_user.email, code, NEW_PASSWORD, NOW)


@pytest.mark.parametrize("seconds_into_period", [0, 899])
def test_code_lasts_at_least_15_and_less_than_30_minutes(
    db_session, verified_user, seconds_into_period
):
    sent_at = NOW + timedelta(seconds=seconds_into_period)
    code = create_account_code(verified_user, "reset-password", sent_at)
    with pytest.raises(WrongAccountCodeError):
        reset_password_with_code(
            db_session, verified_user.email, code, NEW_PASSWORD, sent_at + timedelta(minutes=30)
        )
    reset_password_with_code(
        db_session, verified_user.email, code, NEW_PASSWORD, sent_at + timedelta(minutes=15)
    )


def test_code_for_another_purpose_or_account_is_refused(db_session, verified_user, make_user):
    other_user = make_user("other@example.com")
    for code in (
        create_account_code(verified_user, "verify-email", NOW),
        create_account_code(other_user, "reset-password", NOW),
        "ế" * 8,
    ):
        with pytest.raises(WrongAccountCodeError):
            reset_password_with_code(db_session, verified_user.email, code, NEW_PASSWORD, NOW)


def test_unverified_or_locked_account_cannot_be_recovered(db_session, verified_user, make_user):
    unverified_user = make_user("typo@example.com")
    verified_user.locked_at = NOW
    db_session.add(verified_user)
    db_session.commit()
    for user in (unverified_user, verified_user):
        assert find_recoverable_user(db_session, user.email) is None
        code = create_account_code(user, "reset-password", NOW)
        with pytest.raises(WrongAccountCodeError):
            reset_password_with_code(db_session, user.email, code, NEW_PASSWORD, NOW)


def test_short_new_password_is_refused(db_session, verified_user):
    code = create_account_code(verified_user, "reset-password", NOW)
    with pytest.raises(InvalidPasswordError):
        reset_password_with_code(db_session, verified_user.email, code, "short", NOW)


def test_verifying_email_needs_the_right_code(db_session, make_user):
    user = make_user("viet@example.com")
    with pytest.raises(WrongAccountCodeError):
        verify_email_with_code(db_session, user, "aaaa-aaaa", NOW)
    assert user.email_verified_at is None
    verify_email_with_code(db_session, user, create_account_code(user, "verify-email", NOW), NOW)
    assert as_utc(user.email_verified_at) == NOW
