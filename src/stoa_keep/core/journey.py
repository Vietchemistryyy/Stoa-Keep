"""Chặng đường của mỗi người cùng app, hiện trong trang hồ sơ (CORE-17).

Chỉ là con số của chính người đó, không so sánh với ai và không đếm chuỗi ngày: lỡ một hôm thì con
số không mất đi. Module tự đăng ký như thẻ trang chủ (`core/home_cards.py`).
"""

from collections.abc import Callable
from dataclasses import dataclass
from datetime import datetime

from sqlmodel import Session

from stoa_keep.core.clock import as_utc, utc_now
from stoa_keep.core.users import User, logical_today_for


@dataclass(frozen=True)
class JourneyFigure:
    """Ví dụ (12, "bài suy ngẫm đã viết")."""

    value: int
    label: str


JourneyFigureBuilder = Callable[[Session, User], JourneyFigure]
_journey_figure_builders: list[JourneyFigureBuilder] = []


def register_journey_figure(builder: JourneyFigureBuilder) -> None:
    """Đăng ký trùng thì bỏ qua, vì test tạo app nhiều lần."""
    if builder not in _journey_figure_builders:
        _journey_figure_builders.append(builder)


def build_journey(session: Session, user: User, now: datetime | None = None) -> list[JourneyFigure]:
    """Ngày tạo tài khoản là ngày thứ nhất."""
    now = now or utc_now()
    first_day = logical_today_for(user, as_utc(user.created_at))
    days = (logical_today_for(user, now) - first_day).days + 1
    return [
        JourneyFigure(days, "ngày cùng Stoa Keep"),
        *(builder(session, user) for builder in _journey_figure_builders),
    ]
