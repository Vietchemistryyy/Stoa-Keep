"""Phần suy ngẫm trong file xuất dữ liệu (CORE-04), đăng ký trong main.py."""

from collections.abc import Iterator

from sqlmodel import Session, col, select

from stoa_keep.core.data_export import ExportRow, ExportTable
from stoa_keep.core.users import User
from stoa_keep.modules.reflection.models import ReflectionEntry


def _entry_rows(session: Session, user: User) -> Iterator[ExportRow]:
    entries = session.exec(
        select(ReflectionEntry)
        .where(ReflectionEntry.user_id == user.id)
        .order_by(col(ReflectionEntry.entry_date))
        .execution_options(yield_per=100)
    )
    for entry in entries:
        if not entry.is_blank:
            yield (
                entry.entry_date,
                entry.mood,
                entry.did_well,
                entry.could_improve,
                entry.do_differently,
                entry.free_text,
                entry.updated_at,
            )


EXPORT_TABLES = (
    ExportTable(
        name="reflections",
        csv_name="suy-ngam",
        columns={
            "entry_date": "Ngày",
            "mood": "Tâm trạng (1 đến 5)",
            "did_well": "Làm tốt điều gì",
            "could_improve": "Chưa tốt điều gì",
            "do_differently": "Mai làm khác điều gì",
            "free_text": "Viết tự do",
            "updated_at": "Sửa lần cuối",
        },
        rows=_entry_rows,
    ),
)
