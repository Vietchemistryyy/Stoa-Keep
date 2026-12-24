from urllib.parse import parse_qs, urlsplit

import pytest
from sqlmodel import select

from stoa_keep.core.config import get_settings
from stoa_keep.core.google_sign_in import GoogleIdentity, GoogleSignInError
from stoa_keep.core.users import User


@pytest.fixture
def google_client(client, monkeypatch):
    """Bật đăng nhập bằng Google; Google giả luôn xác nhận `viet@example.com`."""
    monkeypatch.setenv("STOA_GOOGLE_CLIENT_ID", "client-id")
    monkeypatch.setenv("STOA_GOOGLE_CLIENT_SECRET", "client-secret")
    get_settings.cache_clear()
    monkeypatch.setattr(
        "stoa_keep.web.google_login.fetch_google_identity",
        lambda code, attempt, redirect_uri: GoogleIdentity(
            subject="google-1", email="viet@example.com", is_mailbox_owner=True
        ),
    )
    return client


def return_from_google(client, next_path="/", **changes):
    """Bấm nút Google rồi quay lại app, như thể Google vừa xác nhận xong."""
    start = client.get("/login/google", params={"next": next_path}, follow_redirects=False)
    state = parse_qs(urlsplit(start.headers["location"]).query)["state"][0]
    return client.get(
        "/login/google/callback",
        params={"state": state, "code": "code"} | changes,
        follow_redirects=False,
    )


def test_button_is_hidden_until_google_is_configured(client):
    for path in ("/login", "/signup"):
        assert "/login/google" not in client.get(path).text
    for path in ("/login/google", "/login/google/callback", "/login/google/link"):
        assert client.get(path, follow_redirects=False).status_code == 404


def test_button_keeps_the_page_the_visitor_wanted(google_client):
    assert 'href="/login/google?next=/expenses"' in google_client.get("/login?next=/expenses").text
    assert 'href="/login/google"' in google_client.get("/signup").text


def test_button_leads_to_google_with_the_callback_address(google_client):
    response = google_client.get("/login/google", follow_redirects=False)
    location = urlsplit(response.headers["location"])
    assert location.hostname == "accounts.google.com"
    assert parse_qs(location.query)["redirect_uri"] == ["http://testserver/login/google/callback"]


def test_new_visitor_is_signed_up_and_taken_to_the_wanted_page(google_client, db_session):
    response = return_from_google(google_client, "/expenses")
    assert response.headers["location"] == "/expenses"
    assert google_client.get("/expenses", follow_redirects=False).status_code == 200
    assert db_session.exec(select(User)).one().google_subject == "google-1"
    assert "chưa có mật khẩu" in google_client.get("/password").text


def test_new_visitor_receives_the_welcome_email(google_client, monkeypatch):
    monkeypatch.setenv("STOA_EMAIL_API_KEY", "khoa-gui-thu-trong-test")
    monkeypatch.setenv("STOA_EMAIL_SENDER_ADDRESS", "sender@example.com")
    get_settings.cache_clear()
    emails = []
    monkeypatch.setattr("stoa_keep.web.account_emails.send_email", emails.append)
    return_from_google(google_client)
    google_client.post("/logout")
    return_from_google(google_client)
    assert [email.recipient for email in emails] == ["viet@example.com"]


def test_closed_signup_is_explained(google_client, monkeypatch, db_session):
    monkeypatch.setenv("STOA_SIGNUP_ENABLED", "false")
    get_settings.cache_clear()
    response = return_from_google(google_client)
    assert response.status_code == 400
    assert "đang đóng đăng ký" in response.text
    assert db_session.exec(select(User)).all() == []


def test_answer_from_another_sign_in_is_refused(google_client, db_session):
    response = return_from_google(google_client, state="state-cua-nguoi-khac")
    assert response.status_code == 400
    assert "stoa_session" not in response.cookies
    google_client.cookies.delete("stoa_google_attempt")
    response = google_client.get("/login/google/callback?state=&code=code")
    assert response.status_code == 400
    assert db_session.exec(select(User)).all() == []


def test_cancelling_at_google_returns_to_login(google_client):
    response = return_from_google(google_client, code="", error="access_denied")
    assert response.headers["location"] == "/login"


def test_problem_at_google_is_shown_on_login_page(google_client, monkeypatch):
    def refuse(*_):
        raise GoogleSignInError("Google chưa xác nhận được. Hãy thử lại")

    monkeypatch.setattr("stoa_keep.web.google_login.fetch_google_identity", refuse)
    response = return_from_google(google_client)
    assert response.status_code == 400
    assert "Google chưa xác nhận được. Hãy thử lại." in response.text


def test_unverified_account_is_linked_after_its_password(
    google_client, make_user, password, db_session
):
    user = make_user()
    response = return_from_google(google_client, "/expenses")
    assert response.headers["location"] == "/login/google/link"
    assert "stoa_session" not in response.cookies
    assert "viet@example.com" in google_client.get("/login/google/link").text

    for wrong_password in ("", "sai-mat-khau"):
        response = google_client.post("/login/google/link", data={"password": wrong_password})
        assert response.status_code == 400
    response = google_client.post(
        "/login/google/link", data={"password": password}, follow_redirects=False
    )
    assert response.headers["location"] == "/expenses"
    db_session.refresh(user)
    assert user.google_subject == "google-1"

    google_client.post("/logout")
    assert return_from_google(google_client).headers["location"] == "/"


def test_guessing_the_password_while_linking_is_limited(google_client, make_user, password):
    make_user()
    return_from_google(google_client)
    for _ in range(5):
        google_client.post("/login/google/link", data={"password": "sai-mat-khau"})
    response = google_client.post("/login/google/link", data={"password": password})
    assert response.status_code == 429


def test_link_page_needs_a_google_sign_in_first(google_client, password):
    for method in ("GET", "POST"):
        response = google_client.request(method, "/login/google/link", follow_redirects=False)
        assert response.headers["location"] == "/login"
