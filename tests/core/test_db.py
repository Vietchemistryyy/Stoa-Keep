import time
import traceback
from concurrent.futures import ThreadPoolExecutor

import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient
from sqlalchemy import text
from sqlalchemy.exc import IntegrityError
from sqlmodel import Session

from stoa_keep.core.auth import DatabaseSession
from stoa_keep.core.db import get_engine


def test_database_error_does_not_contain_what_the_user_wrote(migrated_database, make_user):
    """Postgres chép cả dòng dữ liệu vào lỗi, SQLAlchemy chép tham số: cả hai không được ra log."""
    statement = text(
        "INSERT INTO expense_category (user_id, name, sort_order, is_archived, icon)"
        " VALUES (:user_id, :name, 0, false, NULL)"
    )
    # Đặt ngoài lời gọi: traceback in lại dòng code, nên chữ viết ngay ở đó sẽ bị tính nhầm là lộ
    values = {"user_id": make_user().id, "name": "chuyện riêng"}
    with pytest.raises(IntegrityError) as caught, get_engine().begin() as connection:
        connection.execute(statement, values)
    logged = "".join(traceback.format_exception(caught.value))
    assert "chuyện riêng" not in logged
    assert "icon" in logged  # vẫn đủ để biết lỗi ở cột nào


def test_many_simultaneous_requests_do_not_run_out_of_connections(migrated_database):
    """Mỗi request giữ một kết nối rồi mở thêm một, như khi dựng trang và đọc chủ đề cảnh nền."""
    app = FastAPI()

    @app.get("/page")
    def page(session: DatabaseSession) -> None:
        session.connection()
        time.sleep(0.05)  # đủ lâu để mọi request đang chạy đều giữ kết nối thứ nhất
        with Session(get_engine()) as second_session:
            second_session.connection()

    with TestClient(app) as client, ThreadPoolExecutor(60) as visitors:
        responses = list(visitors.map(lambda _: client.get("/page"), range(60)))
    assert [response.status_code for response in responses] == [200] * 60
