"""Mở ảnh do người dùng gửi lên một cách an toàn. Dùng cho ảnh đại diện và ảnh trong nhóm.

File gửi lên là dữ liệu không đáng tin: tên và kiểu do người gửi tự khai nên không dùng tới, chỉ
tin nội dung mà Pillow đọc được.
"""

from collections.abc import Iterator
from contextlib import contextmanager
from io import BytesIO
from threading import Lock

from PIL import Image

# Mỗi lần chỉ giải mã một ảnh, vì máy chủ chỉ có 512 MB cho cả app. Tốn nhất là WebP: thư viện giữ
# vài bản đầy đủ cùng lúc, ảnh 12 triệu điểm cần thêm 190 tới 260 MB (ADR-0012)
_decoding_lock = Lock()


class InvalidPictureError(ValueError):
    """Ảnh không dùng được; thông báo viết cho người dùng đọc."""


@contextmanager
def open_picture(
    content: bytes, formats: tuple[str, ...] = ("JPEG", "PNG", "WEBP")
) -> Iterator[Image.Image]:
    """Mở ảnh để đọc và vẽ lại bên trong khối `with`; ảnh khác phải chờ tới khi khối này xong.

    File quá nặng, quá nhiều điểm ảnh, hỏng hoặc sai loại thì báo `InvalidPictureError`.
    """
    if len(content) > 8 * 1024 * 1024:
        raise InvalidPictureError("Ảnh nặng quá, tối đa 8 MB")
    too_many_pixels = "Ảnh quá lớn, tối đa 12,5 triệu điểm ảnh. Hãy thu nhỏ ảnh rồi thử lại"
    try:
        with _decoding_lock, Image.open(BytesIO(content), formats=formats) as picture:
            # Vừa đủ cho ảnh 4032 x 3024 của điện thoại khi trình duyệt không thu nhỏ trước được
            if picture.width * picture.height > 12_500_000:
                raise InvalidPictureError(too_many_pixels)
            yield picture
    except InvalidPictureError:
        raise
    except Image.DecompressionBombError as error:
        raise InvalidPictureError(too_many_pixels) from error
    except (EOFError, OSError, SyntaxError, ValueError) as error:  # Pillow báo khi file hỏng
        names = {"JPEG": "JPEG", "PNG": "PNG", "WEBP": "WebP", "GIF": "GIF"}
        *others, last = (names[picture_format] for picture_format in formats)
        raise InvalidPictureError(
            f"Không đọc được ảnh này. Hãy chọn ảnh {', '.join(others)} hoặc {last}"
        ) from error
