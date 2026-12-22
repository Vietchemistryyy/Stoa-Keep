from datetime import UTC, datetime

import pytest

from stoa_keep.core.users import get_user_by_email, grant_admin


@pytest.fixture
def admin_client(logged_in_client, db_session):
    grant_admin(db_session, logged_in_client.user.email)
    return logged_in_client


def test_admin_sees_every_account(admin_client, make_user):
    make_user("other@example.com")
    page = admin_client.get("/admin")
    assert page.status_code == 200
    assert "viet@example.com" in page.text
    assert "other@example.com" in page.text
    assert "Có 2 tài khoản" in page.text


def test_account_creation_date_uses_admin_timezone(admin_client, db_session):
    admin_client.user.created_at = datetime(2026, 12, 21, 18, 0, tzinfo=UTC)
    db_session.add(admin_client.user)
    db_session.commit()
    assert "Tạo ngày 22/12/2026" in admin_client.get("/admin").text


def test_account_list_does_not_expose_password_hash(admin_client):
    assert "argon2" not in admin_client.get("/admin").text


def test_normal_user_gets_404_from_admin_page(logged_in_client):
    page = logged_in_client.get("/admin")
    assert page.status_code == 404
    assert "viet@example.com" not in page.text


def test_visitor_is_redirected_to_login_from_admin_page(client):
    response = client.get("/admin", follow_redirects=False)
    assert response.status_code == 303
    assert response.headers["location"] == "/login?next=/admin"


def test_admin_link_is_hidden_from_normal_user(logged_in_client):
    assert 'href="/admin"' not in logged_in_client.get("/").text


def test_admin_link_is_shown_to_admin(admin_client):
    assert 'href="/admin"' in admin_client.get("/").text


def test_signup_form_cannot_create_admin(client, db_session, password):
    response = client.post(
        "/signup",
        data={
            "email": "sneaky@example.com",
            "password": password,
            "password_confirmation": password,
            "is_admin": "true",
        },
        follow_redirects=False,
    )
    assert response.status_code == 303
    assert get_user_by_email(db_session, "sneaky@example.com").is_admin is False
    assert client.get("/admin").status_code == 404
