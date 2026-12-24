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


def _keep_gif(
    picture: Image.Image, content: bytes, *, max_kilobytes: int, max_side: int
) -> PreparedImage:
    """GIF giữ nguyên file gốc: vẽ lại từng khung hình quá chậm với 0,1 CPU của máy chủ."""
    if len(content) > max_kilobytes * 1024:
        size = "1 MB" if max_kilobytes == 1024 else f"{max_kilobytes} KB"
        raise InvalidPictureError(f"GIF nặng quá, tối đa {size}")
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
    """Ảnh tĩnh được vẽ lại thành WebP cạnh dài tối đa 1280 điểm, không kèm vị trí chụp."""
    with open_picture(content, formats=("JPEG", "PNG", "WEBP", "GIF")) as picture:
        if picture.format == "GIF":
            return _keep_gif(picture, content, max_kilobytes=1024, max_side=800)
        return _redraw_as_webp(picture, max_side=1280)


def prepare_emoji(content: bytes) -> PreparedImage:
    """Emoji hiện cao nhất khoảng 32 điểm, nên 96 điểm đủ nét cho cả màn hình điện thoại."""
    with open_picture(content, formats=("JPEG", "PNG", "WEBP", "GIF")) as picture:
        if picture.format == "GIF":
            return _keep_gif(picture, content, max_kilobytes=128, max_side=256)
        return _redraw_as_webp(picture, max_side=96)
