import base64
import json
from datetime import UTC, datetime
from urllib.parse import parse_qs, urlsplit

import httpx2
import pytest

from stoa_keep.core.config import get_settings
from stoa_keep.core.google_sign_in import (
    GoogleIdentity,
    GoogleSignInAttempt,
    GoogleSignInError,
    PasswordRequiredError,
    SignupClosedError,
    fetch_google_identity,
    link_google_account,
    seal,
    sign_in_with_google,
    start_google_sign_in,
    unseal,
)
from stoa_keep.core.users import AccountLockedError, authenticate

NOW = datetime(2026, 12, 24, 12, tzinfo=UTC)
CALLBACK = "https://stoa.example.com/login/google/callback"
ATTEMPT = GoogleSignInAttempt(state="state", nonce="nonce", code_verifier="verifier", next_path="/")
VALID_CLAIMS = {
    "iss": "https://accounts.google.com",
    "aud": "client-id",
    "exp": int(NOW.timestamp()) + 3600,
    "nonce": "nonce",
    "sub": "google-1",
    "email": "Viet@Gmail.com",
    "email_verified": True,
}


@pytest.fixture(autouse=True)
def google_settings(monkeypatch, test_settings):
    monkeypatch.setenv("STOA_GOOGLE_CLIENT_ID", "client-id")
    monkeypatch.setenv("STOA_GOOGLE_CLIENT_SECRET", "client-secret")
    get_settings.cache_clear()


@pytest.fixture
def google_answers(monkeypatch):
    """Thay lời gọi mạng: Google trả ID token có các thông tin này, hoặc một mã lỗi."""
    requests = []

    def set_answer(claims=None, status=200):
        payload = base64.urlsafe_b64encode(json.dumps(claims).encode()).rstrip(b"=").decode()

        def answer(request):
            requests.append(parse_qs(request.read().decode()))
            return httpx2.Response(status, json={"id_token": f"header.{payload}.signature"})

        def post(url, **options):
            with httpx2.Client(transport=httpx2.MockTransport(answer)) as client:
                return client.post(url, **options)

        monkeypatch.setattr(httpx2, "post", post)
        return requests

    return set_answer


def identity(email="viet@example.com", subject="google-1", is_mailbox_owner=True):
    return GoogleIdentity(subject=subject, email=email, is_mailbox_owner=is_mailbox_owner)


def test_google_page_address_asks_only_for_email():
    url, attempt = start_google_sign_in(CALLBACK, "/expenses")
    query = parse_qs(urlsplit(url).query)
    assert query["scope"] == ["openid email"]
    assert query["redirect_uri"] == [CALLBACK]
    assert query["state"] == [attempt.state]
    assert query["code_challenge_method"] == ["S256"]
    assert attempt.code_verifier not in url
    assert "client-secret" not in url


def test_code_is_exchanged_for_identity(google_answers):
    requests = google_answers(VALID_CLAIMS)
    assert fetch_google_identity("code-1", ATTEMPT, CALLBACK, NOW) == identity("viet@gmail.com")
    assert requests[0]["code"] == ["code-1"]
    assert requests[0]["code_verifier"] == ["verifier"]
    assert requests[0]["client_secret"] == ["client-secret"]


@pytest.mark.parametrize(
    "changes",
    [
        {"iss": "https://evil.example.com"},
        {"aud": "another-app"},
        {"exp": int(NOW.timestamp())},
        {"nonce": "another-sign-in"},
        {"email_verified": False},
        {"sub": ""},
    ],
    ids=lambda changes: next(iter(changes)),
)
def test_identity_not_meant_for_this_sign_in_is_refused(google_answers, changes):
    google_answers(VALID_CLAIMS | changes)
    with pytest.raises(GoogleSignInError):
        fetch_google_identity("code", ATTEMPT, CALLBACK, NOW)


@pytest.mark.parametrize(
    ("changes", "is_mailbox_owner"),
    [
        ({"email": "viet@company.com", "hd": "company.com"}, True),
        ({"email": "viet@yahoo.com"}, False),
        ({"email": "viet@fake-gmail.com"}, False),
    ],
)
def test_only_mailboxes_run_by_google_count_as_owned(google_answers, changes, is_mailbox_owner):
    google_answers(VALID_CLAIMS | changes)
    found = fetch_google_identity("code", ATTEMPT, CALLBACK, NOW)
    assert found.is_mailbox_owner is is_mailbox_owner


def test_google_refusal_is_reported_without_leaking_the_answer(google_answers, caplog):
    google_answers(VALID_CLAIMS, status=400)
    with pytest.raises(GoogleSignInError):
        fetch_google_identity("code", ATTEMPT, CALLBACK, NOW)
    assert "400" in caplog.text
    assert "Gmail.com" not in caplog.text


def test_unreachable_google_is_reported(monkeypatch):
    def fail(url, **options):
        raise httpx2.ConnectTimeout("timeout")

    monkeypatch.setattr(httpx2, "post", fail)
    with pytest.raises(GoogleSignInError):
        fetch_google_identity("code", ATTEMPT, CALLBACK, NOW)


def test_sealed_cookie_opens_only_unchanged_and_as_the_same_type():
    sealed = seal(ATTEMPT)
    assert unseal(GoogleSignInAttempt, sealed) == ATTEMPT
    assert "verifier" not in sealed
    assert unseal(GoogleSignInAttempt, sealed[:-6] + "AAAAA=") is None
    assert unseal(GoogleIdentity, sealed) is None
    assert unseal(GoogleSignInAttempt, None) is None


def test_new_google_user_gets_an_account_without_password(db_session):
    user, is_new = sign_in_with_google(db_session, identity(), allows_signup=True)
    assert is_new
    assert user.email_verified_at is not None
    assert not user.has_password
    assert authenticate(db_session, user.email, "") is None
    assert sign_in_with_google(db_session, identity(), allows_signup=False) == (user, False)


def test_closed_signup_refuses_only_new_accounts(db_session, make_user):
    with pytest.raises(SignupClosedError):
        sign_in_with_google(db_session, identity("new@example.com"), allows_signup=False)
    make_user(email="viet@example.com")
    with pytest.raises(PasswordRequiredError):
        sign_in_with_google(db_session, identity(), allows_signup=False)


def test_verified_account_is_linked_and_keeps_its_password(db_session, make_user, password):
    user = make_user()
    user.email_verified_at = NOW
    db_session.commit()
    assert sign_in_with_google(db_session, identity(), allows_signup=False) == (user, False)
    assert user.google_subject == "google-1"
    assert authenticate(db_session, user.email, password) == user


def test_unverified_account_is_not_linked_by_email_alone(db_session, make_user):
    user = make_user()
    with pytest.raises(PasswordRequiredError):
        sign_in_with_google(db_session, identity(), allows_signup=True)
    assert user.google_subject is None


def test_email_run_elsewhere_is_not_enough_to_link(db_session, make_user):
    user = make_user()
    user.email_verified_at = NOW
    db_session.commit()
    with pytest.raises(PasswordRequiredError):
        sign_in_with_google(db_session, identity(is_mailbox_owner=False), allows_signup=True)


def test_account_keeps_its_first_google_account(db_session, make_user):
    user = link_google_account(db_session, make_user(), identity())
    assert user.email_verified_at is not None
    with pytest.raises(GoogleSignInError):
        sign_in_with_google(db_session, identity(subject="google-2"), allows_signup=True)
    assert user.google_subject == "google-1"


def test_account_is_found_by_google_id_after_the_google_email_changes(db_session, make_user):
    user = link_google_account(db_session, make_user(), identity())
    renamed = identity("renamed@example.com")
    assert sign_in_with_google(db_session, renamed, allows_signup=True) == (user, False)


@pytest.mark.parametrize("is_linked", [True, False])
def test_locked_account_cannot_enter_with_google(db_session, make_user, is_linked):
    user = make_user()
    user.email_verified_at = user.locked_at = NOW
    user.google_subject = "google-1" if is_linked else None
    db_session.commit()
    with pytest.raises(AccountLockedError):
        sign_in_with_google(db_session, identity(), allows_signup=True)
