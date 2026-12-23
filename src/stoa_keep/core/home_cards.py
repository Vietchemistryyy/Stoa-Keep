"""Thẻ của từng tính năng trên trang chủ.

`web` không được import module, nên mỗi module tự đăng ký một hàm dựng thẻ, `main.py` gọi lúc khởi
động. Cùng cách làm với hook tạo user và ADR-0009.
"""

from collections.abc import Callable
from dataclasses import dataclass

from sqlmodel import Session

from stoa_keep.core.users import User


@dataclass(frozen=True)
class HomeCard:
    """`figures` là các cặp (nhãn, giá trị đã định dạng), ví dụ ("Hôm nay", "75.000 ₫")."""

    title: str
    tagline: str
    path: str
    figures: list[tuple[str, str]]


HomeCardBuilder = Callable[[Session, User], HomeCard]
_home_card_builders: list[HomeCardBuilder] = []


def register_home_card(builder: HomeCardBuilder) -> None:
    """Đăng ký trùng thì bỏ qua, vì test tạo app nhiều lần."""
    if builder not in _home_card_builders:
        _home_card_builders.append(builder)


def build_home_cards(session: Session, user: User) -> list[HomeCard]:
    return [builder(session, user) for builder in _home_card_builders]
