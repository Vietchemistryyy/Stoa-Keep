"""Kiểm tra và thu nhỏ ảnh gửi trong nhóm trước khi lưu (ADR-0017)."""

from dataclasses import dataclass
from io import BytesIO

from PIL import Image, ImageOps

from stoa_keep.core.pictures import InvalidPictureError, open_picture


@dataclass(frozen=True)
class PreparedImage:
    content: bytes
    content_type: str
    width: int
    height: int


def _check_file_size(content: bytes, max_kilobytes: int) -> None:
    kilobytes = -(-len(content) // 1024)
    if kilobytes > max_kilobytes:
        size = (
            f"{kilobytes / 1024:.1f} MB".replace(".", ",")
            if kilobytes > 1000
            else f"{kilobytes} KB"
        )
        raise InvalidPictureError(f"File này nặng {size}, tối đa {max_kilobytes} KB")


def _keep_gif(picture: Image.Image, content: bytes, max_side: int) -> PreparedImage:
    """GIF giữ nguyên file gốc: vẽ lại từng khung hình quá chậm với 0,1 CPU của máy chủ."""
    if max(picture.size) > max_side:
        raise InvalidPictureError(f"GIF lớn quá, tối đa {max_side} x {max_side} điểm ảnh")
    if getattr(picture, "n_frames", 1) > 300:
        raise InvalidPictureError("GIF dài quá, tối đa 300 khung hình")
    picture.seek(0)
    picture.load()
    return PreparedImage(content, "image/gif", *picture.size)


def _redraw_as_webp(picture: Image.Image, max_side: int) -> PreparedImage:
    has_transparency = picture.has_transparency_data
    picture.thumbnail((max_side, max_side))
    redrawn = ImageOps.exif_transpose(picture).convert("RGBA" if has_transparency else "RGB")
    # Chép điểm ảnh sang ảnh trống để không mang theo EXIF và các dữ liệu khác của file gốc
    clean = Image.new(redrawn.mode, redrawn.size)
    clean.paste(redrawn)
    encoded = BytesIO()
    clean.save(encoded, "WEBP", quality=80)
    return PreparedImage(encoded.getvalue(), "image/webp", *clean.size)


def prepare_group_image(content: bytes) -> PreparedImage:
    """Ảnh tĩnh được vẽ lại thành WebP cạnh dài tối đa 1280 điểm, không kèm vị trí chụp.

    Trình duyệt đã thu nhỏ trước khi gửi, nên file quá 500 KB là ảnh gốc gửi thẳng.
    """
    _check_file_size(content, 500)
    with open_picture(content, formats=("JPEG", "PNG", "WEBP", "GIF")) as picture:
        if picture.format == "GIF":
            return _keep_gif(picture, content, max_side=800)
        return _redraw_as_webp(picture, max_side=1280)


def prepare_link_image(content: bytes) -> PreparedImage:
    """Ảnh trong thẻ xem trước của link hiện rộng khoảng 300 điểm; GIF chỉ lấy khung hình đầu."""
    with open_picture(content, formats=("JPEG", "PNG", "WEBP", "GIF")) as picture:
        return _redraw_as_webp(picture, max_side=640)


def prepare_emoji(content: bytes) -> PreparedImage:
    """Emoji hiện cao nhất khoảng 32 điểm, nên 96 điểm đủ nét cho cả màn hình điện thoại."""
    _check_file_size(content, 500)
    with open_picture(content, formats=("JPEG", "PNG", "WEBP", "GIF")) as picture:
        if picture.format == "GIF":
            _check_file_size(content, 128)
            return _keep_gif(picture, content, max_side=256)
        return _redraw_as_webp(picture, max_side=96)
