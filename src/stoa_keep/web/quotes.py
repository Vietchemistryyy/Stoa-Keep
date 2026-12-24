"""Câu trích dẫn khắc kỷ trên trang mở đầu và cuối trang chủ.

Chỉ thêm câu có trong tác phẩm gốc và ghi vị trí vào `reference`, vì rất nhiều câu "khắc kỷ" trên
mạng bị gán sai tác giả. Bản tiếng Việt do dự án tự dịch, không chép từ sách đã
xuất bản.
"""

from dataclasses import dataclass
from datetime import date, datetime


@dataclass(frozen=True)
class Quote:
    """Một câu trích dẫn; `reference` là vị trí trong bản gốc để kiểm tra lại, không hiện ra."""

    text: str
    author: str
    work: str
    reference: str
    # Phần đứng trước tên sách, khi câu này do một tác giả khác kể lại
    introduction: str = ""


OPENING_QUOTES = [
    Quote(
        text="Không phải ta có quá ít thời gian, mà là ta đã lãng phí quá nhiều.",
        author="Seneca",
        work="Về sự ngắn ngủi của cuộc đời",
        reference="De Brevitate Vitae 1.3",
    ),
    Quote(
        text="Không nơi nào bình yên hơn chính tâm hồn mình.",
        author="Marcus Aurelius",
        work="Suy tưởng",
        reference="Meditations 4.3",
    ),
    Quote(
        text="Ta thường khổ vì tưởng tượng nhiều hơn vì thực tại.",
        author="Seneca",
        work="Những bức thư đạo đức",
        reference="Epistulae Morales 13.4",
    ),
    Quote(
        text="Nghĩ mãi về điều gì, tâm hồn sẽ nhuốm màu điều ấy.",
        author="Marcus Aurelius",
        work="Suy tưởng",
        reference="Meditations 5.16",
    ),
    Quote(
        text="Điều làm ta phiền muộn không phải là sự việc, mà là cách ta nhìn nhận nó.",
        author="Epictetus",
        work="Cẩm nang",
        reference="Enchiridion 5",
    ),
]

MORNING_QUOTES = [
    Quote(
        text="Sáng nào ngại dậy, hãy tự nhủ: ta dậy để làm việc của một con người.",
        author="Marcus Aurelius",
        work="Suy tưởng",
        reference="Meditations 5.1",
    ),
    Quote(
        text="Trong lúc ta trì hoãn, cuộc đời vụt trôi qua.",
        author="Seneca",
        work="Những bức thư đạo đức",
        reference="Epistulae Morales 1.2",
    ),
    Quote(
        text="Có những điều nằm trong tay ta, và có những điều thì không.",
        author="Epictetus",
        work="Cẩm nang",
        reference="Enchiridion 1",
    ),
    OPENING_QUOTES[0],
    OPENING_QUOTES[3],
]

MIDDAY_QUOTES = [
    Quote(
        text="Vật cản trên đường lại giúp ta đi tiếp trên chính con đường ấy.",
        author="Marcus Aurelius",
        work="Suy tưởng",
        reference="Meditations 5.20",
    ),
    Quote(
        text="Đừng bàn mãi người tốt phải thế nào. Hãy là người như thế.",
        author="Marcus Aurelius",
        work="Suy tưởng",
        reference="Meditations 10.16",
    ),
    OPENING_QUOTES[1],
    OPENING_QUOTES[2],
    OPENING_QUOTES[4],
]

EVENING_QUOTES = [
    Quote(
        text="Hôm nay mình khá hơn ở điểm nào?",
        author="Sextius",
        work="Bàn về cơn giận",
        reference="De Ira 3.36.1",
        introduction="Câu Sextius tự hỏi mỗi tối, Seneca kể lại trong",
    ),
    Quote(
        text="Đừng hoãn lại điều gì. Mỗi ngày, hãy tính sổ sòng phẳng với cuộc đời.",
        author="Seneca",
        work="Những bức thư đạo đức",
        reference="Epistulae Morales 101.7",
    ),
    Quote(
        text="Khi đi ngủ, hãy vui vẻ tự nhủ: ta đã sống.",
        author="Seneca",
        work="Những bức thư đạo đức",
        reference="Epistulae Morales 12.9",
    ),
    OPENING_QUOTES[1],
    OPENING_QUOTES[4],
]


@dataclass(frozen=True)
class ClosingQuotes:
    """Các câu ở cuối trang chủ cho một buổi trong ngày."""

    title: str
    quotes: list[Quote]


def closing_quotes_for(local_now: datetime, today: date) -> ClosingQuotes:
    """Các câu hợp với buổi trong ngày, theo giờ địa phương của người dùng.

    Câu đầu của mỗi buổi luôn đứng đầu; các câu sau đổi thứ tự theo ngày để mỗi hôm đọc một khác.
    Sau nửa đêm vẫn là buổi tối, vì nhiều người viết tổng kết lúc đó (ADR-0006).
    """
    if 4 <= local_now.hour < 11:
        title, quotes = "Cho buổi sáng", MORNING_QUOTES
    elif 11 <= local_now.hour < 18:
        title, quotes = "Cho giữa ngày", MIDDAY_QUOTES
    else:
        title, quotes = "Cho buổi tối", EVENING_QUOTES
    first, *others = quotes
    start = today.toordinal() % len(others)
    return ClosingQuotes(title, [first, *others[start:], *others[:start]])
