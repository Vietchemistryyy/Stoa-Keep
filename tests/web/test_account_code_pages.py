import re

import pytest

from stoa_keep.core.clock import utc_now
from stoa_keep.core.config import get_settings
from stoa_keep.core.email import EmailDeliveryError
from stoa_keep.core.users import authenticate

NEW_PASSWORD = "a-brand-new-password"


@pytest.fixture
def sent_emails(client, monkeypatch):
    """Bật gửi thư, nhưng thư rơi vào danh sách này thay vì ra mạng."""
    monkeypatch.setenv("STOA_EMAIL_API_KEY", "khoa-gui-thu-trong-test")
    monkeypatch.setenv("STOA_EMAIL_SENDER_ADDRESS", "sender@example.com")
    get_settings.cache_clear()
    emails = []
    monkeypatch.setattr("stoa_keep.web.account_codes.send_email", emails.append)
    monkeypatch.setattr("stoa_keep.web.account_emails.send_email", emails.append)
    return emails


@pytest.fixture
def verified_user(db_session, make_user):
    user = make_user("viet@example.com")
    user.email_verified_at = utc_now()
    db_session.add(user)
    db_session.commit()
    return user


def fail_to_send(_email):
    raise EmailDeliveryError("Không gửi được")


def ask_for_code(client, email="viet@example.com"):
    return client.post("/forgot-password", data={"email": email}, follow_redirects=False)


def post_new_password(client, code, email="viet@example.com", new_password=NEW_PASSWORD):
    return client.post(
        "/forgot-password/reset",
        data={
            "email": email,
            "code": code,
            "password": new_password,
            "password_confirmation": new_password,
        },
        follow_redirects=False,
    )


def code_in(email):
    return re.search(r"\b\w{4}-\w{4}\b", email.text).group()


def test_forgotten_password_is_reset_with_code_from_email(
    client, sent_emails, verified_user, db_session
):
    assert 'href="/forgot-password"' in client.get("/login").text
    assert ask_for_code(client).headers["location"] == "/forgot-password/reset"
    assert 'value="viet@example.com"' in client.get("/forgot-password/reset").text

    [email] = sent_emails
    code = code_in(email)
    assert email.recipient == "viet@example.com"
    assert code in email.html
    assert code not in email.subject
    assert post_new_password(client, code).headers["location"] == "/"
    assert client.get("/expenses", follow_redirects=False).status_code == 200
    assert authenticate(db_session, "viet@example.com", NEW_PASSWORD) is not None


def test_google_account_sets_its_first_password(client, sent_emails, verified_user, db_session):
    verified_user.password_hash = ""
    verified_user.google_subject = "google-subject"
    db_session.add(verified_user)
    db_session.commit()
    ask_for_code(client)
    assert post_new_password(client, code_in(sent_emails[0])).headers["location"] == "/"
    assert authenticate(db_session, "viet@example.com", NEW_PASSWORD) is not None


def test_page_answers_the_same_for_emails_that_cannot_be_recovered(
    client, sent_emails, verified_user, make_user
):
    make_user("unverified@example.com")
    answers = []
    for email in ("viet@example.com", "unverified@example.com", "nobody@example.com"):
        response = ask_for_code(client, email)
        page = client.get("/forgot-password/reset").text.replace(email, "")
        wrong_code_page = post_new_password(client, "aaaa-aaaa", email)
        answers.append(
            (
                response.status_code,
                response.headers["location"],
                page,
                wrong_code_page.status_code,
                wrong_code_page.text.replace(email, ""),
            )
        )
    assert answers[0] == answers[1] == answers[2]
    assert [email.recipient for email in sent_emails] == ["viet@example.com"]


def test_failed_delivery_does_not_reveal_the_account(
    client, sent_emails, verified_user, monkeypatch
):
    monkeypatch.setattr("stoa_keep.web.account_emails.send_email", fail_to_send)
    assert ask_for_code(client).headers["location"] == "/forgot-password/reset"


def test_wrong_code_changes_nothing(client, sent_emails, verified_user, db_session, password):
    response = post_new_password(client, "aaaa-aaaa")
    assert response.status_code == 400
    assert "Mã chưa đúng" in response.text
    assert authenticate(db_session, "viet@example.com", password) is not None


def test_every_field_is_checked_at_once(client, sent_emails):
    response = client.post("/forgot-password/reset", data={"password": "short"})
    assert response.status_code == 400
    for message in ("Bạn chưa nhập email", "Bạn chưa nhập mã", "Mật khẩu quá ngắn"):
        assert message in response.text


def test_guessing_codes_is_stopped(client, sent_emails, verified_user):
    for _ in range(10):
        assert post_new_password(client, "aaaa-aaaa").status_code == 400
    assert post_new_password(client, "aaaa-aaaa").status_code == 429


def test_one_mailbox_receives_at_most_five_codes_an_hour(client, sent_emails, verified_user):
    for _ in range(5):
        assert ask_for_code(client).status_code == 303
    assert ask_for_code(client, " Viet@Example.com ").status_code == 429
    assert len(sent_emails) == 5


def test_one_visitor_cannot_ask_for_many_emails(client, sent_emails):
    for number in range(10):
        assert ask_for_code(client, f"person{number}@example.com").status_code == 303
    assert ask_for_code(client, "another@example.com").status_code == 429


def test_email_with_accents_and_broken_cookie_do_not_crash(client, sent_emails):
    assert ask_for_code(client, "việt@example.com").status_code == 303
    assert "việt@example.com" in client.get("/forgot-password/reset").text
    client.cookies.clear()
    client.cookies.set("stoa_reset_email", "khong-phai-hex")
    assert client.get("/forgot-password/reset").status_code == 200


def test_bad_email_is_explained(client, sent_emails):
    response = ask_for_code(client, "khong-phai-email")
    assert response.status_code == 400
    assert "Email chưa đúng dạng" in response.text


def test_pages_are_hidden_when_app_cannot_send_email(logged_in_client):
    assert logged_in_client.get("/forgot-password").status_code == 404
    assert "/profile/email/code" not in logged_in_client.get("/profile").text
    logged_in_client.cookies.delete("stoa_session")
    assert "/forgot-password" not in logged_in_client.get("/login").text


def test_existing_account_verifies_email_from_profile(sent_emails, logged_in_client, db_session):
    client = logged_in_client
    assert "/profile/email/code" in client.get("/profile").text
    response = client.post("/profile/email/code", follow_redirects=False)
    assert response.headers["location"] == "/profile/email"
    assert "viet@example.com" in client.get("/profile/email").text

    assert client.post("/profile/email", data={"code": "aaaa-aaaa"}).status_code == 400
    assert client.post("/profile/email").status_code == 400
    code = code_in(sent_emails[0])
    response = client.post("/profile/email", data={"code": code}, follow_redirects=False)
    assert response.headers["location"] == "/profile"
    db_session.refresh(client.user)
    assert client.user.email_verified_at is not None

    assert "/profile/email/code" not in client.get("/profile").text
    for method, path in (
        ("GET", "/profile/email"),
        ("POST", "/profile/email"),
        ("POST", "/profile/email/code"),
    ):
        response = client.request(method, path, follow_redirects=False)
        assert response.headers["location"] == "/profile"
    assert len(sent_emails) == 1


def test_verification_email_problems_are_explained(sent_emails, logged_in_client, monkeypatch):
    monkeypatch.setattr("stoa_keep.web.account_codes.send_email", fail_to_send)
    for _ in range(5):
        response = logged_in_client.post("/profile/email/code")
        assert response.status_code == 502
        assert "Chưa gửi được thư" in response.text
    assert logged_in_client.post("/profile/email/code").status_code == 429


def test_guessing_verification_codes_is_stopped(sent_emails, logged_in_client):
    for _ in range(10):
        logged_in_client.post("/profile/email", data={"code": "aaaa-aaaa"})
    response = logged_in_client.post("/profile/email", data={"code": "aaaa-aaaa"})
    assert response.status_code == 429


def test_profile_email_page_requires_login(client, sent_emails):
    response = client.get("/profile/email", follow_redirects=False)
    assert response.headers["location"].startswith("/login")
