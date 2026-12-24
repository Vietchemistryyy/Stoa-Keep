from datetime import timedelta

import pytest
from sqlmodel import select

from stoa_keep.core.clock import as_utc, utc_now
from stoa_keep.core.pending_signups import (
    CodeExpiredError,
    PendingSignup,
    TooManyCodesError,
    WrongCodeError,
    confirm_signup,
    find_pending_signup,
    renew_signup_code,
    start_pending_signup,
)
from stoa_keep.core.users import EmailAlreadyRegisteredError, User, authenticate

NOW = utc_now()


def start(session, password, email="new@example.com", now=NOW):
    """Bắt đầu đăng ký, trả về dòng đang chờ và mã."""
    token, code = start_pending_signup(session, email, password, now)
    return find_pending_signup(session, token, now), code


def wrong(code):
    return "000000" if code != "000000" else "111111"


def test_account_exists_only_after_correct_code(db_session, password):
    pending, code = start(db_session, password, "New@Example.com")
    assert db_session.exec(select(User)).all() == []

    # Dán mã kèm khoảng trắng vẫn được
    user = confirm_signup(db_session, pending, f" {code[:3]} {code[3:]} ", NOW)
    assert user.email == "new@example.com"
    assert as_utc(user.email_verified_at) == NOW
    assert authenticate(db_session, "new@example.com", password) is not None
    assert db_session.exec(select(PendingSignup)).all() == []


def test_database_never_holds_token_or_code(db_session, password):
    token, code = start_pending_signup(db_session, "new@example.com", password, NOW)
    stored = db_session.exec(select(PendingSignup)).one()
    assert token.encode() != stored.token_hash
    assert code.encode() not in stored.code_hash
    assert stored.password_hash != password


def test_five_wrong_codes_make_the_correct_code_useless(db_session, password):
    pending, code = start(db_session, password)
    for _ in range(5):
        with pytest.raises(WrongCodeError):
            confirm_signup(db_session, pending, wrong(code), NOW)
    with pytest.raises(CodeExpiredError):
        confirm_signup(db_session, pending, code, NOW)
    assert db_session.exec(select(User)).all() == []


def test_code_expires_after_fifteen_minutes(db_session, password):
    pending, code = start(db_session, password)
    with pytest.raises(CodeExpiredError):
        confirm_signup(db_session, pending, code, NOW + timedelta(minutes=15))


def test_new_code_replaces_old_code(db_session, password, monkeypatch):
    codes = iter([111111, 222222])
    monkeypatch.setattr("secrets.randbelow", lambda _limit: next(codes))
    pending, old_code = start(db_session, password)
    later = NOW + timedelta(minutes=1)
    new_code = renew_signup_code(db_session, pending, later)
    with pytest.raises(WrongCodeError):
        confirm_signup(db_session, pending, old_code, later)
    assert confirm_signup(db_session, pending, new_code, later).email == "new@example.com"


def test_new_code_needs_one_minute_wait(db_session, password):
    pending, _ = start(db_session, password)
    with pytest.raises(TooManyCodesError):
        renew_signup_code(db_session, pending, NOW + timedelta(seconds=59))


def test_one_email_gets_at_most_five_codes_per_hour(db_session, password):
    pending, _ = start(db_session, password)
    for minute in (1, 2):
        renew_signup_code(db_session, pending, NOW + timedelta(minutes=minute))
    for _ in range(2):
        start(db_session, password)
    with pytest.raises(TooManyCodesError):
        start(db_session, password)
    with pytest.raises(TooManyCodesError):
        renew_signup_code(db_session, pending, NOW + timedelta(minutes=5))
    start(db_session, password, "other@example.com")
    start(db_session, password, now=NOW + timedelta(hours=1))


def test_abandoned_signup_disappears_after_one_hour(db_session, password):
    token, _ = start_pending_signup(db_session, "old@example.com", password, NOW)
    later = NOW + timedelta(hours=1)
    assert find_pending_signup(db_session, token, later) is None
    start(db_session, password, now=later)
    emails = db_session.exec(select(PendingSignup.email)).all()
    assert emails == ["new@example.com"]


def test_typing_someone_elses_email_does_not_reserve_it(db_session, password):
    stranger, _ = start(db_session, "stranger-password")
    owner, owner_code = start(db_session, password)
    # Mã của chủ email không dùng được cho lần đăng ký của người lạ
    if stranger.code_hash != owner.code_hash:
        with pytest.raises(WrongCodeError):
            confirm_signup(db_session, stranger, owner_code, NOW)
    confirm_signup(db_session, owner, owner_code, NOW)
    assert authenticate(db_session, "new@example.com", password) is not None


def test_registered_email_cannot_sign_up_again(db_session, make_user, password):
    pending, code = start(db_session, password, "viet@example.com")
    make_user("viet@example.com")
    with pytest.raises(EmailAlreadyRegisteredError):
        start(db_session, password, "viet@example.com")
    with pytest.raises(EmailAlreadyRegisteredError):
        confirm_signup(db_session, pending, code, NOW)
