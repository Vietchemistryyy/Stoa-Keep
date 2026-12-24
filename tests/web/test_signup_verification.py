import re

import pytest
from sqlmodel import select

from stoa_keep.core.config import get_settings
from stoa_keep.core.email import EmailDeliveryError
from stoa_keep.core.pending_signups import PendingSignup
from stoa_keep.core.users import User


@pytest.fixture
def sent_emails(client, monkeypatch):
    """Bật gửi thư, nhưng thư rơi vào danh sách này thay vì ra mạng."""
    monkeypatch.setenv("STOA_EMAIL_API_KEY", "khoa-gui-thu-trong-test")
    monkeypatch.setenv("STOA_EMAIL_SENDER_ADDRESS", "sender@example.com")
    get_settings.cache_clear()
    emails = []
    monkeypatch.setattr("stoa_keep.web.auth.send_email", emails.append)
    monkeypatch.setattr("stoa_keep.web.account_emails.send_email", emails.append)
    return emails


def fail_to_send(_email):
    raise EmailDeliveryError("Không gửi được")


def post_signup(client, password, email="new@example.com"):
    return client.post(
        "/signup",
        data={"email": email, "password": password, "password_confirmation": password},
        follow_redirects=False,
    )


def post_code(client, code):
    return client.post("/signup/verify", data={"code": code}, follow_redirects=False)


def code_in(email):
    return re.search(r"\b\d{6}\b", email.text).group()


def test_signup_sends_code_then_creates_account_and_welcomes(
    client, sent_emails, password, db_session
):
    response = post_signup(client, password)
    assert response.headers["location"] == "/signup/verify"
    assert "new@example.com" in client.get("/signup/verify").text
    assert db_session.exec(select(User)).all() == []

    code = code_in(sent_emails[0])
    assert code in sent_emails[0].html
    assert post_code(client, code).headers["location"] == "/"
    assert client.get("/expenses", follow_redirects=False).status_code == 200
    assert db_session.exec(select(User)).one().email_verified_at is not None

    welcome = sent_emails[1]
    assert welcome.recipient == "new@example.com"
    assert "Cảm ơn bạn đã tin tưởng" in welcome.html
    assert "http://testserver/" in welcome.text


def test_wrong_code_keeps_visitor_out(client, sent_emails, password, db_session):
    post_signup(client, password)
    code = code_in(sent_emails[0])
    response = post_code(client, "000000" if code != "000000" else "111111")
    assert response.status_code == 400
    assert "Mã chưa đúng" in response.text
    assert db_session.exec(select(User)).all() == []


def test_code_is_useless_in_another_browser(client, sent_emails, password, db_session):
    post_signup(client, password)
    client.cookies.delete("stoa_pending_signup")
    response = post_code(client, code_in(sent_emails[0]))
    assert response.headers["location"] == "/signup?expired=true"
    assert client.get("/signup/verify", follow_redirects=False).headers["location"] == "/signup"
    assert db_session.exec(select(User)).all() == []


def test_asking_for_new_code_too_soon_is_refused(client, sent_emails, password):
    post_signup(client, password)
    response = client.post("/signup/resend", follow_redirects=False)
    assert response.status_code == 429
    assert "đợi một phút" in response.text
    assert len(sent_emails) == 1


def test_new_code_is_sent_after_waiting(client, sent_emails, password, db_session):
    post_signup(client, password)
    pending = db_session.exec(select(PendingSignup)).one()
    pending.code_sent_at = pending.created_at.replace(year=2025)
    db_session.add(pending)
    db_session.commit()
    response = client.post("/signup/resend", follow_redirects=False)
    assert response.headers["location"] == "/signup/verify"
    assert post_code(client, code_in(sent_emails[1])).headers["location"] == "/"


def test_undelivered_code_is_reported_and_can_be_retried(
    client, sent_emails, password, db_session, monkeypatch
):
    monkeypatch.setattr("stoa_keep.web.auth.send_email", fail_to_send)
    for _ in range(6):
        response = post_signup(client, password)
        assert response.status_code == 502
        assert "Chưa gửi được thư" in response.text
    assert db_session.exec(select(PendingSignup)).all() == []


def test_failed_welcome_email_does_not_break_signup(client, sent_emails, password, monkeypatch):
    monkeypatch.setattr("stoa_keep.web.account_emails.send_email", fail_to_send)
    post_signup(client, password)
    assert post_code(client, code_in(sent_emails[0])).headers["location"] == "/"
    assert client.get("/expenses", follow_redirects=False).status_code == 200


def test_closing_signup_also_closes_verification(client, sent_emails, password, monkeypatch):
    post_signup(client, password)
    monkeypatch.setenv("STOA_SIGNUP_ENABLED", "false")
    get_settings.cache_clear()
    assert client.get("/signup/verify").status_code == 404
    assert post_code(client, code_in(sent_emails[0])).status_code == 404
    assert client.post("/signup/resend").status_code == 404


def test_existing_account_without_verified_email_still_logs_in(
    client, sent_emails, make_user, password, log_in
):
    assert make_user("viet@example.com").email_verified_at is None
    log_in(client, "viet@example.com", password)
    assert client.get("/expenses", follow_redirects=False).status_code == 200
