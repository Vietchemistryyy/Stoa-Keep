from datetime import UTC, datetime, timedelta

import pytest
from sqlmodel import Session

from stoa_keep.core.administration import (
    AdminActionType,
    AdminRequiredError,
    OwnAccountError,
    delete_account,
    get_account_statistics,
    list_recent_actions,
    lock_account,
    reset_password,
    set_signup_allowed,
    unlock_account,
)
from stoa_keep.core.config import get_settings
from stoa_keep.core.sessions import create_session, get_user_for_token
from stoa_keep.core.site_settings import is_signup_allowed
from stoa_keep.core.users import UserNotFoundError, authenticate, grant_admin

NOW = datetime(2026, 12, 22, 9, 0, tzinfo=UTC)


@pytest.fixture
def admin(db_session, make_user):
    return grant_admin(db_session, make_user("admin@example.com").email)


def test_reset_password_replaces_old_password_and_sessions(db_session, admin, make_user, password):
    user = make_user("user@example.com")
    token = create_session(db_session, user)
    temporary_password = reset_password(db_session, admin, user.id)
    assert authenticate(db_session, user.email, password) is None
    assert authenticate(db_session, user.email, temporary_password).must_change_password is True
    assert get_user_for_token(db_session, token) is None


def test_reset_password_gives_a_different_password_each_time(db_session, admin, make_user):
    user = make_user("user@example.com")
    first = reset_password(db_session, admin, user.id)
    assert reset_password(db_session, admin, user.id) != first


def test_session_created_while_locking_does_not_work(db_session, admin, make_user):
    user = make_user("user@example.com")
    lock_account(db_session, admin, user.id)
    assert get_user_for_token(db_session, create_session(db_session, user)) is None


def test_every_change_is_recorded_newest_first(db_session, admin, make_user):
    user = make_user("user@example.com")
    lock_account(db_session, admin, user.id, NOW)
    lock_account(db_session, admin, user.id, NOW)  # đã khóa rồi thì không ghi thêm
    unlock_account(db_session, admin, user.id, NOW + timedelta(minutes=1))
    unlock_account(db_session, admin, user.id, NOW + timedelta(minutes=1))
    reset_password(db_session, admin, user.id, NOW + timedelta(minutes=2))
    delete_account(db_session, admin, user.id, NOW + timedelta(minutes=3))
    set_signup_allowed(db_session, admin, False, NOW + timedelta(minutes=4))
    set_signup_allowed(db_session, admin, True, NOW + timedelta(minutes=5))

    actions = list_recent_actions(db_session)
    assert [action.action for action in actions] == [
        AdminActionType.OPEN_SIGNUP,
        AdminActionType.CLOSE_SIGNUP,
        AdminActionType.DELETE_ACCOUNT,
        AdminActionType.RESET,
        AdminActionType.UNLOCK_ACCOUNT,
        AdminActionType.LOCK_ACCOUNT,
    ]
    assert {action.admin_email for action in actions} == {"admin@example.com"}
    assert actions[2].target_email == "user@example.com"


@pytest.mark.parametrize(
    "operation", [reset_password, lock_account, unlock_account, delete_account]
)
def test_admin_cannot_target_own_account(db_session, admin, operation):
    with pytest.raises(OwnAccountError):
        operation(db_session, admin, admin.id)


@pytest.mark.parametrize(
    "operation", [reset_password, lock_account, unlock_account, delete_account]
)
def test_missing_account_is_reported(db_session, admin, operation):
    with pytest.raises(UserNotFoundError):
        operation(db_session, admin, 999_999)


def test_admin_locked_by_another_admin_cannot_lock_back(db_session, admin, make_user):
    """Hai admin khóa nhau: người đến sau vẫn cầm bản đọc cũ của mình nhưng phải bị từ chối."""
    other_admin = grant_admin(db_session, make_user("other-admin@example.com").email)
    with Session(db_session.get_bind()) as other_session:
        stale_other_admin = other_session.merge(other_admin)
        other_session.commit()
        other_session.refresh(stale_other_admin)
        other_session.commit()
        lock_account(db_session, admin, other_admin.id)
        with pytest.raises(AdminRequiredError):
            lock_account(other_session, stale_other_admin, admin.id)


def test_signup_follows_server_configuration_until_admin_chooses(db_session, admin, monkeypatch):
    monkeypatch.setenv("STOA_SIGNUP_ENABLED", "false")
    get_settings.cache_clear()
    assert is_signup_allowed(db_session) is False
    set_signup_allowed(db_session, admin, True)
    assert is_signup_allowed(db_session) is True
    monkeypatch.setenv("STOA_SIGNUP_ENABLED", "true")
    get_settings.cache_clear()
    set_signup_allowed(db_session, admin, False)
    assert is_signup_allowed(db_session) is False


def test_account_statistics_count_recent_accounts(db_session, admin, make_user):
    active = make_user("active@example.com")
    inactive = make_user("inactive@example.com")
    admin.created_at = active.created_at = NOW - timedelta(days=2)
    inactive.created_at = NOW - timedelta(days=31)
    db_session.add_all([admin, active, inactive])
    create_session(db_session, active, NOW - timedelta(days=6))
    create_session(db_session, inactive, NOW - timedelta(days=8))
    lock_account(db_session, admin, inactive.id, NOW)

    statistics = get_account_statistics(db_session, NOW)
    assert statistics.total == 3
    assert statistics.created_last_30_days == 2
    assert statistics.active_last_7_days == 1
    assert statistics.locked == 1
