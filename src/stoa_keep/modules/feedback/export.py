"""Góp ý đã gửi trong file xuất dữ liệu (CORE-04), đăng ký trong main.py."""

from collections.abc import Iterator

from sqlmodel import Session, col, select

from stoa_keep.core.data_export import ExportRow, ExportTable
from stoa_keep.core.users import User
from stoa_keep.modules.feedback.models import FeedbackMessage


def _feedback_rows(session: Session, user: User) -> Iterator[ExportRow]:
    yield from session.exec(
        select(
            FeedbackMessage.created_at,
            FeedbackMessage.kind,
            FeedbackMessage.content,
            FeedbackMessage.handled_at,
        )
        .where(FeedbackMessage.user_id == user.id)
        .order_by(col(FeedbackMessage.id))
        .execution_options(yield_per=500)
    )


EXPORT_TABLES = (
    ExportTable(
        name="feedback",
        csv_name="gop-y",
        columns={
            "sent_at": "Gửi lúc",
            "kind": "Loại (idea: ý tưởng, problem: báo lỗi, other: khác)",
            "content": "Nội dung",
            "handled_at": "Đã xử lý lúc",
        },
        rows=_feedback_rows,
    ),
)
