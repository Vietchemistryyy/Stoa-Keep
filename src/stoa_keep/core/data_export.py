"""Xuất toàn bộ dữ liệu của một người ra file zip gồm JSON, CSV và ảnh (CORE-04, ADR-0024).

`core` không được import module nghiệp vụ, nên mỗi module tự khai báo các bảng của mình và `main.py`
đăng ký lúc khởi động. Dữ liệu được đọc và ghi từng đợt, vì máy chủ chỉ có 512 MB bộ nhớ.
"""

import csv
import json
from collections.abc import Callable, Iterator, Sequence
from dataclasses import dataclass
from datetime import date, datetime
from io import TextIOWrapper
from typing import IO
from zipfile import ZIP_DEFLATED, ZIP_STORED, ZipFile

from sqlmodel import Session

from stoa_keep.core.avatars import UserAvatar
from stoa_keep.core.bank_accounts import get_bank_account
from stoa_keep.core.clock import as_utc, to_local, utc_now
from stoa_keep.core.users import User

type ExportValue = str | int | bool | date | datetime | None
type ExportRow = Sequence[ExportValue]


@dataclass(frozen=True)
class ExportTable:
    """Một bảng trong file xuất. `rows` chỉ được trả dữ liệu thuộc về user nhận vào.

    `columns` là tên trong JSON kèm tiêu đề cột trong CSV, cùng thứ tự với giá trị của mỗi dòng.
    `files` trả từng ảnh đi kèm: đường dẫn trong file zip và nội dung.
    """

    name: str
    csv_name: str
    columns: dict[str, str]
    rows: Callable[[Session, User], Iterator[ExportRow]]
    files: Callable[[Session, User], Iterator[tuple[str, bytes]]] | None = None


def _account_rows(session: Session, user: User) -> Iterator[ExportRow]:
    bank_account = get_bank_account(session, user.id)
    yield (
        user.email,
        user.display_name,
        user.timezone,
        user.day_start_hour,
        user.default_currency,
        user.created_at,
        "anh/dai-dien.webp" if user.avatar_version else None,
        user.color_mode,
        user.scene_theme_key,
        user.has_large_text,
        user.has_still_scene,
        user.own_inscription,
        bank_account.bank.name if bank_account else None,
        bank_account.account_number if bank_account else None,
        bank_account.holder_name if bank_account else None,
    )


def _avatar_file(session: Session, user: User) -> Iterator[tuple[str, bytes]]:
    avatar = session.get(UserAvatar, user.id)
    if avatar is not None:
        yield "anh/dai-dien.webp", avatar.image


_ACCOUNT = ExportTable(
    name="account",
    csv_name="tai-khoan",
    columns={
        "email": "Email",
        "display_name": "Tên hiển thị",
        "timezone": "Múi giờ",
        "day_start_hour": "Giờ bắt đầu ngày mới",
        "default_currency": "Loại tiền",
        "created_at": "Tạo tài khoản lúc",
        "avatar_file": "File ảnh đại diện",
        "color_mode": "Sáng hay tối",
        "scene_theme": "Chủ đề cảnh nền",
        "has_large_text": "Chữ lớn",
        "has_still_scene": "Cảnh đứng yên",
        "own_inscription": "Câu khắc trên đá",
        "bank": "Ngân hàng nhận tiền",
        "bank_account_number": "Số tài khoản nhận tiền",
        "bank_account_holder": "Tên chủ tài khoản nhận tiền",
    },
    rows=_account_rows,
    files=_avatar_file,
)

_tables: dict[str, ExportTable] = {_ACCOUNT.name: _ACCOUNT}


def register_export_table(table: ExportTable) -> None:
    """Đăng ký lại cùng `name` thì thay bảng cũ, vì test tạo app nhiều lần."""
    _tables[table.name] = table


def _json_value(value: ExportValue, timezone: str) -> str | int | None:
    # datetime là lớp con của date nên phải xét trước
    if isinstance(value, datetime):
        return to_local(as_utc(value), timezone).isoformat(timespec="seconds")
    return value.isoformat() if isinstance(value, date) else value


def _csv_value(value: ExportValue, timezone: str) -> str | int | None:
    if isinstance(value, bool):
        return "có" if value else "không"
    # Excel chạy ô bắt đầu bằng các ký tự này như công thức, mà nội dung trong nhóm có thể do người
    # khác viết. Dấu nháy đơn buộc Excel coi ô là chữ
    if isinstance(value, str) and value.startswith(("=", "+", "-", "@", "\t", "\r")):
        return f"'{value}"
    return _json_value(value, timezone)


def _write_json(archive: ZipFile, session: Session, user: User, now: datetime) -> None:
    with (
        archive.open("du-lieu.json", "w") as entry,
        TextIOWrapper(entry, encoding="utf-8") as file,
    ):
        file.write(f'{{\n"exported_at": {json.dumps(_json_value(now, user.timezone))}')
        for table in _tables.values():
            file.write(f',\n"{table.name}": [')
            for index, row in enumerate(table.rows(session, user)):
                values = (_json_value(value, user.timezone) for value in row)
                record = dict(zip(table.columns, values, strict=True))
                file.write(",\n" if index else "\n")
                file.write(json.dumps(record, ensure_ascii=False))
            file.write("\n]")
        file.write("\n}\n")


def _write_csv(archive: ZipFile, session: Session, user: User, table: ExportTable) -> None:
    # utf-8-sig: thiếu dấu hiệu đầu file này thì Excel đọc sai dấu tiếng Việt
    with (
        archive.open(f"csv/{table.csv_name}.csv", "w") as entry,
        TextIOWrapper(entry, encoding="utf-8-sig", newline="") as file,
    ):
        writer = csv.writer(file)
        writer.writerow(table.columns.values())
        for row in table.rows(session, user):
            writer.writerow([_csv_value(value, user.timezone) for value in row])


def write_export(
    session: Session, user: User, target: IO[bytes], now: datetime | None = None
) -> None:
    """Ghi file zip chứa toàn bộ dữ liệu của `user` vào `target`."""
    with ZipFile(target, "w", ZIP_DEFLATED) as archive:
        archive.writestr(
            "doc-truoc.txt",
            "Dữ liệu của bạn trong Stoa Keep\n\n"
            "- csv/: mỗi loại dữ liệu một bảng, mở được bằng Excel hoặc Google Sheets.\n"
            "- du-lieu.json: cùng dữ liệu đó, để chương trình khác đọc.\n"
            "- anh/: ảnh đại diện, ảnh nhóm bạn đã đặt, ảnh bạn đã gửi và emoji bạn đã thêm.\n\n"
            f"Giờ ghi theo múi giờ {user.timezone}. Trong CSV, ô bắt đầu bằng =, +, - hoặc @ có "
            "thêm dấu nháy đơn\nở đầu để Excel không chạy nó như công thức; bản JSON giữ nguyên "
            "chữ gốc.\n\n"
            "Trong nhóm và chat riêng, file chỉ có tin và ảnh bạn gửi, emoji bạn thêm, và khoản "
            "chi bạn trả\nhoặc có phần. Tên nhóm để trống nghĩa là bạn không còn trong nhóm đó.\n",
        )
        _write_json(archive, session, user, now or utc_now())
        for table in _tables.values():
            _write_csv(archive, session, user, table)
        for table in _tables.values():
            for path, content in table.files(session, user) if table.files else ():
                # Ảnh đã nén sẵn, nén lại chỉ tốn CPU
                archive.writestr(path, content, ZIP_STORED)
