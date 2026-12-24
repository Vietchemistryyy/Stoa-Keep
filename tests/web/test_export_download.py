import json
from io import BytesIO
from zipfile import ZipFile

from fastapi.responses import StreamingResponse

from stoa_keep.core.administration import reset_password
from stoa_keep.core.db import get_engine
from stoa_keep.core.users import grant_admin


def test_profile_page_links_to_the_export(logged_in_client):
    assert 'href="/export"' in logged_in_client.get("/profile").text


def test_export_downloads_a_complete_zip(logged_in_client):
    response = logged_in_client.get("/export")
    assert response.status_code == 200
    assert response.headers["content-type"] == "application/zip"
    assert response.headers["content-disposition"].startswith('attachment; filename="stoa-keep-')
    assert response.headers["cache-control"] == "no-store"
    assert int(response.headers["content-length"]) == len(response.content)
    archive = ZipFile(BytesIO(response.content))
    assert archive.testzip() is None
    account = json.loads(archive.read("du-lieu.json"))["account"][0]
    assert account["email"] == "viet@example.com"


def test_export_requires_login(client):
    response = client.get("/export", follow_redirects=False)
    assert response.status_code == 303
    assert response.headers["location"] == "/login?next=/export"


def test_temporary_password_must_be_changed_before_exporting(
    logged_in_client, make_user, db_session, log_in
):
    make_user("admin@example.com")
    admin = grant_admin(db_session, "admin@example.com")
    temporary_password = reset_password(db_session, admin, logged_in_client.user.id)
    log_in(logged_in_client, "viet@example.com", temporary_password)
    response = logged_in_client.get("/export", follow_redirects=False)
    assert (response.status_code, response.headers["location"]) == (303, "/password")


def test_database_is_released_before_the_file_is_sent(logged_in_client, monkeypatch):
    """Người tải bằng mạng chậm không được giữ kết nối database của người khác."""
    connections_while_sending = []

    def recording_stream(chunks, **options):
        connections_while_sending.append(get_engine().pool.checkedout())
        return StreamingResponse(chunks, **options)

    monkeypatch.setattr("stoa_keep.web.data_export.StreamingResponse", recording_stream)
    already_in_use = get_engine().pool.checkedout()  # của fixture
    logged_in_client.get("/export")
    assert connections_while_sending == [already_in_use]
