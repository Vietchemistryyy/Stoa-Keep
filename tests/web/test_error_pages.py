import pytest
from fastapi import HTTPException
from fastapi.testclient import TestClient

from stoa_keep.main import create_app
from stoa_keep.web import scene

HTML = {"accept": "text/html,application/xhtml+xml,*/*;q=0.8"}
JSON = {"accept": "application/json"}


@pytest.fixture
def failing_client(migrated_database):
    """App có một route luôn hỏng, và trả trang lỗi như server thật thay vì ném lỗi vào test."""
    app = create_app()

    @app.get("/broken")
    def broken() -> None:
        raise RuntimeError("mat-khau-database-la-123")

    @app.get("/refused")
    def refused() -> None:
        raise HTTPException(status_code=405, headers={"Allow": "POST"})

    with TestClient(app, raise_server_exceptions=False) as client:
        yield client


@pytest.mark.parametrize("path", ["/khong-co-trang-nay", "/static/khong-co.css"])
def test_unknown_path_shows_html_page_with_link_home(client, path):
    response = client.get(path, headers=HTML)
    assert response.status_code == 404
    assert response.headers["content-type"].startswith("text/html")
    assert "Không có trang này" in response.text
    assert 'href="/"' in response.text
    assert 'lang="vi"' in response.text


def test_api_request_still_gets_json_for_unknown_path(client):
    response = client.get("/khong-co-trang-nay", headers=JSON)
    assert response.status_code == 404
    assert response.json() == {"detail": "Not Found"}


@pytest.mark.parametrize("path", ["/expenses/999999/edit", "/expenses/day/hom-qua"])
def test_missing_or_mistyped_record_shows_not_found_page(logged_in_client, path):
    response = logged_in_client.get(path, headers=HTML)
    assert response.status_code == 404
    assert "Không có trang này" in response.text


def test_mistyped_path_keeps_validation_details_for_api(logged_in_client):
    response = logged_in_client.get("/expenses/day/hom-qua", headers=JSON)
    assert response.status_code == 422
    assert response.json()["detail"][0]["loc"] == ["path", "day"]


def test_error_page_keeps_the_reason_written_by_the_route(logged_in_client):
    response = logged_in_client.get("/expenses?month=thang-nay", headers=HTML)
    assert response.status_code == 400
    assert "Tháng phải có dạng YYYY-MM" in response.text


def test_error_page_keeps_response_headers(failing_client):
    response = failing_client.get("/refused", headers=HTML)
    assert response.status_code == 405
    assert response.headers["allow"] == "POST"
    assert "Method Not Allowed" not in response.text


def test_server_error_page_hides_internal_details(failing_client):
    response = failing_client.get("/broken", headers=HTML)
    assert response.status_code == 500
    assert "Có lỗi ở phía máy chủ" in response.text
    assert 'href="/"' in response.text
    for detail in ("mat-khau-database-la-123", "RuntimeError", "Traceback"):
        assert detail not in response.text


def test_server_error_for_api_hides_internal_details(failing_client):
    response = failing_client.get("/broken", headers=JSON)
    assert response.status_code == 500
    assert response.json() == {"detail": "Internal Server Error"}


def test_server_error_page_works_when_database_is_down(failing_client, monkeypatch):
    def refuse_connection() -> None:
        raise ConnectionError("database-khong-ket-noi-duoc")

    monkeypatch.setattr(scene, "get_engine", refuse_connection)
    response = failing_client.get("/login", headers=HTML)
    assert response.status_code == 500
    assert "Có lỗi ở phía máy chủ" in response.text
    assert "database-khong-ket-noi-duoc" not in response.text


def test_server_error_is_raised_again_for_the_server_to_log(migrated_database):
    app = create_app()

    @app.get("/broken")
    def broken() -> None:
        raise RuntimeError("hong")

    with TestClient(app) as client, pytest.raises(RuntimeError, match="hong"):
        client.get("/broken", headers=HTML)
