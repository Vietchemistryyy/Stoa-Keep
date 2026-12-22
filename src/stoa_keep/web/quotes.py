"""Câu trích dẫn khắc kỷ trên trang mở đầu.

Chỉ thêm câu có trong tác phẩm gốc và ghi rõ vị trí, vì rất nhiều câu "khắc kỷ" trên mạng bị gán sai
tác giả. Bản tiếng Việt là bản dịch riêng của dự án, không chép từ sách dịch đã xuất bản.
"""

from dataclasses import dataclass


@dataclass(frozen=True)
class Quote:
    """Một câu trích dẫn kèm tác giả và vị trí trong tác phẩm gốc."""

    text: str
    author: str
    source: str


OPENING_QUOTES = [
    Quote(
        "Không phải ta có ít thời gian, mà là ta đã để mất quá nhiều.",
        "Seneca",
        "Về sự ngắn ngủi của đời người, 1",
    ),
    Quote(
        "Không nơi ẩn náu nào yên tĩnh hơn chính tâm hồn mình.",
        "Marcus Aurelius",
        "Suy tưởng, IV.3",
    ),
    Quote(
        "Ta khổ vì tưởng tượng nhiều hơn là vì sự thật.",
        "Seneca",
        "Thư gửi Lucilius, 13",
    ),
    Quote(
        "Tâm hồn nhuộm màu những ý nghĩ của chính nó.",
        "Marcus Aurelius",
        "Suy tưởng, V.16",
    ),
    Quote(
        "Điều khiến ta bất an không phải là sự việc, mà là cách ta nhìn sự việc.",
        "Epictetus",
        "Cẩm nang, 5",
    ),
]
