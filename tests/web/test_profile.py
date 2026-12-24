from io import BytesIO

import pytest
from PIL import Image

from stoa_keep.core.administration import reset_password
from stoa_keep.core.profiles import save_profile
from stoa_keep.core.users import grant_admin


@pytest.fixture
def picture() -> bytes:
    file = BytesIO()
    Image.new("RGB", (300, 200), "red").save(file, "PNG")
    return file.getvalue()


def upload(client, content: bytes, display_name: str = ""):
    return client.post(
        "/profile",
        data={"display_name": display_name},
        files={"avatar": ("anh.png", content)},
        follow_redirects=False,
    )


def test_profile_shows_email_as_plain_text(logged_in_client):
    page = logged_in_client.get("/profile").text
    assert "<dd>viet@example.com</dd>" in page
    assert 'name="email"' not in page


def test_display_name_replaces_the_email_part_in_the_header(logged_in_client):
    assert '<span class="account-name">viet</span>' in logged_in_client.get("/").text
    response = logged_in_client.post(
        "/profile", data={"display_name": "  Quốc   Việt "}, follow_redirects=False
    )
    assert response.status_code == 303
    assert '<span class="account-name">Quốc Việt</span>' in logged_in_client.get("/").text
    logged_in_client.post("/profile", data={"display_name": " "})
    assert '<span class="account-name">viet</span>' in logged_in_client.get("/").text


def test_long_display_name_is_refused_and_kept_in_the_field(logged_in_client):
    response = logged_in_client.post("/profile", data={"display_name": "a" * 41})
    assert response.status_code == 400
    assert "Tên dài 41 ký tự, tối đa 40 ký tự." in response.text
    assert f'value="{"a" * 41}"' in response.text


def test_display_name_cannot_inject_html(logged_in_client):
    logged_in_client.post("/profile", data={"display_name": "<img src=x>"})
    assert "<img src=x>" not in logged_in_client.get("/profile").text


def test_uploaded_avatar_is_shown_and_can_be_removed(logged_in_client, db_session, picture):
    assert upload(logged_in_client, picture).status_code == 303
    db_session.refresh(logged_in_client.user)
    address = f"/profile/avatar/{logged_in_client.user.avatar_version}"
    assert f'src="{address}"' in logged_in_client.get("/").text

    image = logged_in_client.get(address)
    assert image.headers["content-type"] == "image/webp"
    assert image.headers["x-content-type-options"] == "nosniff"
    assert image.headers["cache-control"].startswith("private")

    logged_in_client.post("/profile", data={"remove_avatar": "true"})
    assert "/profile/avatar/" + address.rpartition("/")[2] not in logged_in_client.get("/").text
    assert logged_in_client.get(address).status_code == 404


def test_file_that_only_has_an_image_name_is_refused(logged_in_client):
    response = upload(logged_in_client, b"<script>alert(1)</script>")
    assert response.status_code == 400
    assert "Không đọc được ảnh này" in response.text


def test_name_and_avatar_are_saved_with_one_request(logged_in_client, picture):
    assert upload(logged_in_client, picture, "Quốc Việt").status_code == 303
    page = logged_in_client.get("/").text
    assert '<span class="account-name">Quốc Việt</span>' in page
    assert 'src="/profile/avatar/' in page


def test_every_wrong_field_is_explained_after_one_request(logged_in_client):
    page = upload(logged_in_client, b"hong", "a" * 41).text
    assert "Không đọc được ảnh này" in page
    assert "Tên dài 41 ký tự, tối đa 40 ký tự." in page


def test_saving_without_choosing_a_picture_keeps_the_avatar(logged_in_client, picture):
    upload(logged_in_client, picture)
    # Trình duyệt gửi ô file trống thành một phần không có tên file
    empty_file_field = (
        '--ranh-gioi\r\nContent-Disposition: form-data; name="display_name"\r\n\r\nViệt\r\n'
        '--ranh-gioi\r\nContent-Disposition: form-data; name="avatar"; filename=""\r\n'
        "Content-Type: application/octet-stream\r\n\r\n\r\n--ranh-gioi--\r\n"
    )
    response = logged_in_client.post(
        "/profile",
        content=empty_file_field.encode(),
        headers={"Content-Type": "multipart/form-data; boundary=ranh-gioi"},
        follow_redirects=False,
    )
    assert response.status_code == 303
    page = logged_in_client.get("/").text
    assert '<span class="account-name">Việt</span>' in page
    assert 'src="/profile/avatar/' in page


def test_avatar_is_only_served_to_its_owner(
    client, db_session, make_user, password, log_in, picture
):
    owner = make_user("owner@example.com")
    save_profile(db_session, owner, "", picture)
    address = f"/profile/avatar/{owner.avatar_version}"
    assert client.get(address, follow_redirects=False).status_code == 303
    make_user("admin@example.com")
    grant_admin(db_session, "admin@example.com")
    log_in(client, "admin@example.com", password)
    assert client.get(address).status_code == 404


def test_too_large_request_is_stopped_before_it_is_stored(client):
    """Chưa đăng nhập, không khai Content-Length, vẫn không gửi được quá 10 MB."""
    chunks = (b"x" * 1024 * 1024 for _ in range(12))
    response = client.post(
        "/login",
        content=chunks,
        headers={"Content-Type": "application/x-www-form-urlencoded"},
    )
    assert response.status_code == 413


def test_account_menu_reaches_profile_password_and_logout(logged_in_client):
    page = logged_in_client.get("/").text
    menu = page.partition('id="account-menu"')[2].partition("</details>")[0]
    assert 'href="/profile"' in menu
    assert 'href="/password"' in menu
    assert 'action="/logout"' in menu


def test_account_with_temporary_password_only_gets_password_and_logout(
    client, db_session, make_user, log_in
):
    make_user("admin@example.com")
    admin = grant_admin(db_session, "admin@example.com")
    user = make_user()
    log_in(client, user.email, reset_password(db_session, admin, user.id))
    page = client.get("/password").text
    assert 'href="/profile"' not in page
    assert 'action="/logout"' in page
    assert client.get("/profile", follow_redirects=False).headers["location"] == "/password"
