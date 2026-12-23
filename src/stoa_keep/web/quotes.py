"""Câu trích dẫn khắc kỷ trên trang mở đầu và cuối trang chủ.

Chỉ thêm câu có trong tác phẩm gốc và ghi vị trí vào `reference`, vì rất nhiều câu "khắc kỷ" trên
mạng bị gán sai tác giả. Bản tiếng Việt do dự án tự dịch, không chép từ sách đã
xuất bản.
"""

from dataclasses import dataclass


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

# Cuối trang chủ luôn mở đầu bằng câu hỏi cho buổi tối, bấm "Câu khác" mới sang các câu còn lại
CLOSING_QUOTES = [
    Quote(
        text="Hôm nay mình khá hơn ở điểm nào?",
        author="Sextius",
        work="Bàn về cơn giận",
        reference="De Ira 3.36.1",
        introduction="Câu Sextius tự hỏi mỗi tối, Seneca kể lại trong",
    ),
    *OPENING_QUOTES,
]
