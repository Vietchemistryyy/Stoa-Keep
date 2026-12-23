"""Các mục trên trang tổng kết cuối ngày (ADR-0009).

Trang nằm ở `web`, không được import module, nên mỗi module tự khai báo mục của mình và `main.py`
đăng ký lúc khởi động. Trang chỉ biết danh sách mục và đường dẫn để mỗi mục tự tải nội dung.
"""

from dataclasses import dataclass


@dataclass(frozen=True)
class DailyReviewSection:
    """`partial_path` trả mảnh HTML của mục, nhận ngày đang xem qua tham số `date`.

    `scripts` là các file trong `web/static/` mà mục cần, vì mảnh HTML không tự nạp được script.
    """

    key: str
    title: str
    order: int
    partial_path: str
    scripts: tuple[str, ...] = ()
    is_in_scene: bool = False  # nằm trong cảnh đầu trang, không phải trong một ô
    is_wide: bool = False  # chiếm cả bề ngang trang
    is_today_only: bool = False  # không có nghĩa khi xem lại ngày cũ


_sections: dict[str, DailyReviewSection] = {}


def register_section(section: DailyReviewSection) -> None:
    """Đăng ký lại cùng `key` thì thay mục cũ, vì test tạo app nhiều lần."""
    _sections[section.key] = section


def sections() -> list[DailyReviewSection]:
    return sorted(_sections.values(), key=lambda section: section.order)
