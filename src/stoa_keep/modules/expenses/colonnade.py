"""Hàng cột trong cảnh đầu trang chi tiêu: mỗi danh mục một cây cột, chi càng nhiều cột càng cao."""

from dataclasses import dataclass

from stoa_keep.core.money import Money, sum_money
from stoa_keep.modules.expenses.models import ExpenseCategory
from stoa_keep.modules.expenses.service import CategoryShare


@dataclass(frozen=True)
class Column:
    name: str
    icon: str
    total: Money | None  # None: danh mục chưa có khoản chi nào trong tháng, chỉ có bệ đá
    height_percent: float  # so với cây cột cao nhất, tính từ mặt đất nên so sánh được bằng mắt


def build_colonnade(
    shares: list[CategoryShare], active_categories: list[ExpenseCategory]
) -> list[Column]:
    """Nhiều hơn 9 danh mục thì các mục nhỏ nhất gộp thành một cột "Còn lại"; danh sách theo danh
    mục bên dưới vẫn kể đủ từng mục.

    Ít hơn 7 thì thêm bệ đá của các danh mục chưa chi cho đủ hàng, để tháng mới bắt đầu vẫn ra dáng
    một hàng cột đang chờ dựng.
    """
    bars = [
        (share.name, share.icon, share.total) for share in shares if share.total.amount_minor > 0
    ]
    if len(bars) > 9:
        rest = [total for _, _, total in bars[8:]]
        bars = [*bars[:8], ("Còn lại", "other", sum_money(rest, rest[0].currency))]
    tallest = max((total.amount_minor for _, _, total in bars), default=1)
    spent_names = {share.name for share in shares if share.total.amount_minor > 0}
    waiting = [category for category in active_categories if category.name not in spent_names]
    return [
        Column(name, icon, total, round(total.amount_minor * 100 / tallest, 1))
        for name, icon, total in bars
    ] + [
        Column(category.name, category.icon, None, 0)
        for category in waiting[: max(0, 7 - len(bars))]
    ]
