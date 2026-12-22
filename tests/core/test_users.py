from datetime import UTC, date, datetime

import pytest
from sqlalchemy.exc import IntegrityError
from sqlmodel import select

from stoa_keep.core import users
from stoa_keep.core.passwords import hash_password, verify_password
from stoa_keep.core.users import (
    EmailAlreadyRegisteredError,
    User,
    UserError,
    UserNotFoundError,
    authenticate,
    create_user,
    get_user,
    get_user_by_email,
    grant_admin,
    list_users,
    logical_today_for,
    register_user_created_hook,
)

VALID_PASSWORD = "correct-horse-battery"


@pytest.fixture(autouse=True)
def isolated_hooks():
    saved = list(users._user_created_hooks)
    users.clear_user_created_hooks()
    yield
    users.clear_user_created_hooks()
    users._user_created_hooks.extend(saved)


def test_create_user_uses_defaults_and_hashes_password(db_session, password):
    user = create_user(db_session, "  Viet@Example.COM ", password)

    assert user.id is not None
    assert user.email == "viet@example.com"
    assert user.timezone == "Asia/Ho_Chi_Minh"
    assert user.day_start_hour == 4
    assert user.default_currency == "VND"
    assert password not in user.password_hash
    assert user.password_hash.startswith("$argon2")
    assert user.created_at is not None


def test_same_password_gives_different_hashes(password):
    assert hash_password(password) != hash_password(password)
    assert verify_password(hash_password(password), password)
    assert not verify_password("not-a-hash", password)


def test_duplicate_email_is_rejected_case_insensitively(db_session, password):
    create_user(db_session, "viet@example.com", password)
    with pytest.raises(EmailAlreadyRegisteredError):
        create_user(db_session, "VIET@example.com", password)


@pytest.mark.parametrize(
    ("email", "candidate_password", "options"),
    [
        ("not-an-email", VALID_PASSWORD, {}),
        ("viet@example.com", "short", {}),
        ("viet@example.com", VALID_PASSWORD, {"timezone": "Mars/Olympus"}),
        ("viet@example.com", VALID_PASSWORD, {"day_start_hour": 24}),
        ("viet@example.com", VALID_PASSWORD, {"default_currency": "ABC"}),
    ],
)
def test_invalid_user_data_is_rejected(db_session, email, candidate_password, options):
    with pytest.raises(UserError):
        create_user(db_session, email, candidate_password, **options)
    assert db_session.exec(select(User)).all() == []


def test_database_rejects_invalid_day_start_hour_even_without_service(db_session):
    # Ràng buộc CHECK trong database là tuyến phòng thủ cuối (system design mục 5.9)
    db_session.add(User(email="raw@example.com", password_hash="x", day_start_hour=30))
    with pytest.raises(IntegrityError):
        db_session.commit()


def test_database_rejects_uppercase_email_even_without_service(db_session):
    db_session.add(User(email="Raw@Example.com", password_hash="x"))
    with pytest.raises(IntegrityError):
        db_session.commit()


def test_get_user_and_get_user_by_email(db_session, password):
    user = create_user(db_session, "viet@example.com", password)
    assert get_user(db_session, user.id) == user
    assert get_user_by_email(db_session, "VIET@EXAMPLE.COM") == user
    assert get_user_by_email(db_session, "other@example.com") is None


def test_authenticate(db_session, password):
    user = create_user(db_session, "viet@example.com", password)
    assert authenticate(db_session, "Viet@Example.com", password) == user
    assert authenticate(db_session, "viet@example.com", "wrong-password") is None
    assert authenticate(db_session, "nobody@example.com", password) is None


def test_user_created_hook_runs_in_same_transaction(db_session, password):
    seen = []
    register_user_created_hook(lambda session, user: seen.append(user.id))
    user = create_user(db_session, "viet@example.com", password)
    assert seen == [user.id]


def test_failing_hook_rolls_back_user_creation(db_session, password):
    def broken_hook(session, user):
        raise RuntimeError("module lỗi")

    register_user_created_hook(broken_hook)
    with pytest.raises(RuntimeError):
        create_user(db_session, "viet@example.com", password)
    assert get_user_by_email(db_session, "viet@example.com") is None


def test_logical_today_for_uses_user_settings():
    # 17:30 UTC ngày 16 là 0:30 sáng ngày 17 ở Việt Nam
    moment = datetime(2026, 12, 16, 17, 30, tzinfo=UTC)
    night_owl = User(email="a@example.com", password_hash="x", day_start_hour=4)
    calendar_person = User(email="b@example.com", password_hash="x", day_start_hour=0)
    assert logical_today_for(night_owl, now=moment) == date(2026, 12, 16)
    assert logical_today_for(calendar_person, now=moment) == date(2026, 12, 17)


def test_new_user_is_not_admin(db_session, password):
    assert create_user(db_session, "viet@example.com", password).is_admin is False


def test_grant_admin_twice_keeps_admin(db_session, password):
    create_user(db_session, "viet@example.com", password)
    assert grant_admin(db_session, "viet@example.com").is_admin is True
    assert grant_admin(db_session, "viet@example.com").is_admin is True


def test_grant_admin_rejects_unknown_email(db_session):
    with pytest.raises(UserNotFoundError):
        grant_admin(db_session, "nobody@example.com")


def test_list_users_returns_oldest_first(db_session, password):
    for email in ("first@example.com", "second@example.com"):
        create_user(db_session, email, password)
    assert [user.email for user in list_users(db_session)] == [
        "first@example.com",
        "second@example.com",
    ]
