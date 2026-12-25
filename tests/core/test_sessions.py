from datetime import UTC, datetime, timedelta

from sqlmodel import select

from stoa_keep.core.sessions import (
    UserSession,
    create_session,
    delete_all_sessions,
    delete_session,
    get_user_for_token,
    record_activity,
)

NOW = datetime(2026, 12, 21, 12, 0, tzinfo=UTC)


def test_session_expires_after_fourteen_days_without_use(db_session, make_user):
    user = make_user()
    token = create_session(db_session, user, now=NOW)

    assert get_user_for_token(db_session, token, now=NOW).id == user.id
    assert get_user_for_token(db_session, token, now=NOW + timedelta(days=14)) is None
    # Phiên hết hạn bị xóa luôn khỏi database
    assert db_session.exec(select(UserSession)).all() == []


def test_using_the_app_restarts_the_fourteen_days(db_session, make_user):
    user = make_user()
    token = create_session(db_session, user, now=NOW)

    # Cứ 13 ngày vào một lần thì vẫn đăng nhập, dù đã qua lâu hơn 14 ngày kể từ lúc đăng nhập
    for days in (13, 26, 39, 52):
        assert get_user_for_token(db_session, token, now=NOW + timedelta(days=days)).id == user.id
    assert get_user_for_token(db_session, token, now=NOW + timedelta(days=66)) is None


def test_each_login_gets_a_different_token(db_session, make_user):
    user = make_user()
    assert create_session(db_session, user) != create_session(db_session, user)


def test_unknown_token_returns_none(db_session):
    assert get_user_for_token(db_session, "unknown") is None


def test_delete_session_only_affects_that_device(db_session, make_user):
    user = make_user()
    laptop = create_session(db_session, user, now=NOW)
    phone = create_session(db_session, user, now=NOW)
    delete_session(db_session, laptop)
    assert get_user_for_token(db_session, laptop, now=NOW) is None
    assert get_user_for_token(db_session, phone, now=NOW).id == user.id


def test_delete_all_sessions_logs_out_everywhere(db_session, make_user):
    user = make_user()
    tokens = [create_session(db_session, user, now=NOW) for _ in range(3)]
    delete_all_sessions(db_session, user.id)
    assert all(get_user_for_token(db_session, token, now=NOW) is None for token in tokens)


def test_last_seen_is_updated_at_most_every_five_minutes(db_session, make_user):
    user = make_user()
    token = create_session(db_session, user, now=NOW)

    get_user_for_token(db_session, token, now=NOW + timedelta(minutes=2))
    stored = db_session.exec(select(UserSession)).one()
    assert stored.last_seen_at.replace(tzinfo=UTC) == NOW

    get_user_for_token(db_session, token, now=NOW + timedelta(minutes=6))
    db_session.refresh(stored)
    assert stored.last_seen_at.replace(tzinfo=UTC) == NOW + timedelta(minutes=6)


def test_activity_is_recorded_about_every_minute(db_session, make_user):
    user = make_user()
    for seconds, recorded in [(0, 0), (30, 0), (60, 60)]:
        record_activity(db_session, user, now=NOW + timedelta(seconds=seconds))
        db_session.refresh(user)
        assert user.last_active_at.replace(tzinfo=UTC) == NOW + timedelta(seconds=recorded)


def test_background_requests_do_not_count_as_activity(db_session, make_user):
    user = make_user()
    token = create_session(db_session, user, now=NOW)
    get_user_for_token(db_session, token, now=NOW + timedelta(hours=1))
    db_session.refresh(user)
    assert user.last_active_at.replace(tzinfo=UTC) == NOW


def test_deleting_user_deletes_their_sessions(db_session, make_user):
    user = make_user()
    create_session(db_session, user)
    db_session.delete(user)
    db_session.commit()
    assert db_session.exec(select(UserSession)).all() == []
