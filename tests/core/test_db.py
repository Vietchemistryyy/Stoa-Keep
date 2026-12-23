import traceback

import pytest
from sqlalchemy import text
from sqlalchemy.exc import IntegrityError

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
