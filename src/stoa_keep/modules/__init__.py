"""Các tính năng nghiệp vụ, mỗi tính năng một package con.

Cấu trúc chuẩn của một module (ví dụ `expenses`):

    modules/expenses/
        __init__.py
        models.py     # bảng database (SQLModel, table=True)
        schemas.py    # dữ liệu vào/ra của API (Pydantic), tách khỏi model
        service.py    # logic nghiệp vụ, không biết gì về HTTP
        router.py     # route FastAPI, chỉ gọi service
        templates/    # template riêng của module (tùy chọn)

Quy tắc phụ thuộc: router -> service -> models. Module không import lẫn nhau trực tiếp;
cần dùng chung thì đưa phần chung vào `core`. Module cần AI thì gọi qua `stoa_keep.ai`.
Router của module được đăng ký trong `stoa_keep.main.create_app`.
"""
