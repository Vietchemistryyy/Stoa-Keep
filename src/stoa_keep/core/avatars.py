"""Ảnh đại diện của user, lưu trong database (CORE-11, ADR-0012).

File gửi lên là dữ liệu không đáng tin: tên và kiểu do người gửi tự khai nên không dùng tới. App tự
giải mã, vẽ lại thành ảnh vuông nhỏ rồi mới lưu. File gốc, cùng vị trí chụp ghi trong đó, không được
giữ lại.
"""

import hashlib
from io import BytesIO

from PIL import Image, ImageOps
from sqlalchemy import Column, ForeignKey, LargeBinary
from sqlmodel import Field, Session

from stoa_keep.core.db import BigIntegerId, TimestampedModel
from stoa_keep.core.pictures import InvalidPictureError, open_picture
from stoa_keep.core.users import User, UserError


class UserAvatar(TimestampedModel, table=True):
    """Tách khỏi bảng `user` vì bảng đó được đọc ở mọi request, còn ảnh thì trình duyệt đã nhớ."""

    __tablename__ = "user_avatar"

    user_id: int = Field(
        sa_column=Column(
            BigIntegerId,
            ForeignKey("user.id", ondelete="CASCADE"),
            primary_key=True,
            autoincrement=False,
        )
    )
    image: bytes = Field(sa_type=LargeBinary, nullable=False)


class InvalidAvatarError(UserError):
    pass


def _draw_square(picture: Image.Image) -> bytes:
    """Xoay theo hướng chụp, cắt phần giữa và mã hóa lại thành WebP vuông 384 điểm.

    Ảnh mới được vẽ từ đầu nên không mang theo dữ liệu nào khác của file gốc.
    """
    # Thu nhỏ trước khi đổi hệ màu, để không phải giữ thêm một bản đầy đủ trong bộ nhớ
    picture.thumbnail((1536, 1536))
    visible = ImageOps.fit(ImageOps.exif_transpose(picture).convert("RGBA"), (384, 384))
    square = Image.new("RGB", visible.size, "#f1ebdc")  # chỗ trong suốt thành màu giấy
    square.paste(visible, mask=visible)
    encoded = BytesIO()
    square.save(encoded, "WEBP", quality=85)
    return encoded.getvalue()


def prepare_avatar(content: bytes) -> bytes:
    """Đổi file người dùng gửi lên thành ảnh sẵn sàng để lưu, hoặc báo `InvalidAvatarError`."""
    try:
        with open_picture(content) as picture:
            return _draw_square(picture)
    except InvalidPictureError as error:
        raise InvalidAvatarError(str(error)) from error


def replace_avatar(session: Session, user: User, image: bytes | None) -> None:
    """Thay ảnh bằng ảnh đã qua `prepare_avatar`; None là bỏ ảnh, quay về chữ cái đầu.

    Chưa commit, để `save_profile` lưu ảnh cùng lúc với tên.
    """
    avatar = session.get(UserAvatar, user.id)
    if image is None:
        user.avatar_version = None
        if avatar is not None:
            session.delete(avatar)
        return
    avatar = avatar or UserAvatar(user_id=user.id, image=image)
    avatar.image = image
    user.avatar_version = hashlib.sha256(image).hexdigest()
    session.add(avatar)


def get_avatar(session: Session, user: User, version: str) -> bytes | None:
    """Ảnh hiện tại của chính user này; `version` của ảnh cũ hoặc của người khác thì trả None."""
    if user.avatar_version is None or user.avatar_version != version:
        return None
    avatar = session.get(UserAvatar, user.id)
    return avatar.image if avatar else None
