"""Lưu hồ sơ: tên hiển thị và ảnh đại diện trong cùng một lần (CORE-11)."""

from sqlmodel import Session

from stoa_keep.core.avatars import InvalidAvatarError, prepare_avatar, replace_avatar
from stoa_keep.core.users import InvalidDisplayNameError, User, UserError, clean_display_name


class InvalidProfileError(UserError):
    """`messages` ghép tên ô với lỗi của ô đó, để người dùng thấy mọi lỗi trong một lần gửi."""

    def __init__(self, messages: dict[str, str]) -> None:
        super().__init__(". ".join(messages.values()))
        self.messages = messages


def save_profile(
    session: Session,
    user: User,
    display_name: str,
    new_avatar: bytes | None = None,
    remove_avatar: bool = False,
) -> None:
    """Lưu tên và ảnh cùng lúc; một ô không hợp lệ thì không ô nào được lưu.

    Không có `new_avatar` thì giữ ảnh cũ, trừ khi `remove_avatar`. Có cả hai thì dùng ảnh mới.
    """
    messages: dict[str, str] = {}
    name = image = None
    try:
        name = clean_display_name(display_name)
    except InvalidDisplayNameError as error:
        messages["display_name"] = str(error)
    try:
        image = prepare_avatar(new_avatar) if new_avatar is not None else None
    except InvalidAvatarError as error:
        messages["avatar"] = str(error)
    if messages:
        raise InvalidProfileError(messages)
    session.refresh(user, with_for_update=True)  # hai lần lưu cùng lúc thì lần lượt từng lần
    user.display_name = name
    if image is not None or remove_avatar:
        replace_avatar(session, user, image)
    session.add(user)
    session.commit()
