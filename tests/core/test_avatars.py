from concurrent.futures import ThreadPoolExecutor
from io import BytesIO
from time import sleep

import pytest
from PIL import Image
from sqlmodel import select

from stoa_keep.core import avatars
from stoa_keep.core.administration import delete_account
from stoa_keep.core.avatars import (
    InvalidAvatarError,
    UserAvatar,
    get_avatar,
    prepare_avatar,
    remove_avatar,
    set_avatar,
)
from stoa_keep.core.users import grant_admin


def picture_file(
    size: tuple[int, int] = (600, 400), color="red", mode="RGB", file_format="PNG", **options
) -> bytes:
    file = BytesIO()
    Image.new(mode, size, color).save(file, file_format, **options)
    return file.getvalue()


def open_avatar(content: bytes) -> Image.Image:
    return Image.open(BytesIO(prepare_avatar(content)))


@pytest.mark.parametrize("file_format", ["JPEG", "PNG", "WEBP"])
def test_avatar_is_redrawn_as_small_square_webp(file_format):
    avatar = open_avatar(picture_file(file_format=file_format))
    assert (avatar.format, avatar.size) == ("WEBP", (384, 384))


@pytest.mark.parametrize("mode", ["L", "P", "RGBA", "I;16", "1"])
def test_avatar_accepts_every_common_color_mode(mode):
    assert open_avatar(picture_file(color=0, mode=mode)).mode == "RGB"


def test_avatar_keeps_no_location_or_other_metadata():
    exif = Image.Exif()
    exif[0x010F] = "Hang-may-anh"
    exif.get_ifd(0x8825)[2] = (21.0, 1.0, 42.0)  # vĩ độ nơi chụp
    original = picture_file(file_format="JPEG", exif=exif)
    assert Image.open(BytesIO(original)).getexif().get_ifd(0x8825)

    stored = prepare_avatar(original)
    assert b"Hang-may-anh" not in stored
    assert not Image.open(BytesIO(stored)).getexif()


def test_avatar_follows_the_direction_the_phone_was_held():
    picture = Image.new("RGB", (400, 400), "blue")
    picture.paste("red", (0, 0, 400, 200))  # nửa trên màu đỏ
    exif = Image.Exif()
    exif[0x0112] = 6  # phải xoay 90 độ theo chiều kim đồng hồ khi hiện
    file = BytesIO()
    picture.save(file, "JPEG", exif=exif)
    avatar = open_avatar(file.getvalue())
    assert avatar.getpixel((330, 190))[0] > 200
    assert avatar.getpixel((50, 190))[2] > 200


def test_transparent_part_becomes_paper_color():
    red, green, blue = open_avatar(picture_file(mode="RGBA", color=(0, 0, 0, 0))).getpixel((9, 9))
    assert min(red, green, blue) > 200


@pytest.mark.parametrize(
    "content",
    [
        b"<svg xmlns='http://www.w3.org/2000/svg'><script>alert(1)</script></svg>",
        b"<html><script>alert(1)</script></html>",
        picture_file(file_format="GIF"),
        picture_file(file_format="BMP"),
        picture_file()[:200],
        picture_file(file_format="JPEG")[:300],
    ],
    ids=["svg", "html", "gif", "bmp", "truncated png", "truncated jpeg"],
)
def test_other_and_broken_files_are_refused(content):
    with pytest.raises(InvalidAvatarError, match="Không đọc được ảnh này"):
        prepare_avatar(content)


@pytest.mark.parametrize("size", [(4100, 3075), (20000, 20000)])
def test_picture_with_too_many_pixels_is_refused(size):
    """File nén chỉ vài chục KB nhưng bung ra hàng trăm MB."""
    with pytest.raises(InvalidAvatarError, match="tối đa 12,5 triệu điểm ảnh"):
        prepare_avatar(picture_file(size, color=0, mode="1"))


def test_full_size_phone_photo_is_accepted():
    """Trình duyệt tắt JavaScript thì ảnh gốc của điện thoại được gửi thẳng lên."""
    assert open_avatar(picture_file((4032, 3024), file_format="JPEG")).size == (384, 384)


def test_pictures_sent_at_the_same_time_are_decoded_one_by_one(monkeypatch):
    """Hai ảnh lớn giải mã cùng lúc có thể vượt bộ nhớ của máy chủ."""
    running = []
    most_running = []

    def slow_draw(content: bytes) -> bytes:
        running.append(content)
        most_running.append(len(running))
        sleep(0.02)
        running.remove(content)
        return content

    monkeypatch.setattr(avatars, "_draw_square", slow_draw)
    with ThreadPoolExecutor(4) as pool:
        assert len(list(pool.map(prepare_avatar, [b"1", b"2", b"3", b"4"]))) == 4
    assert max(most_running) == 1


def test_empty_and_heavy_files_are_refused():
    with pytest.raises(InvalidAvatarError, match="chưa chọn ảnh"):
        prepare_avatar(b"")
    with pytest.raises(InvalidAvatarError, match="tối đa 8 MB"):
        prepare_avatar(b"x" * (8 * 1024 * 1024 + 1))


def test_new_avatar_replaces_the_old_one(db_session, make_user):
    user = make_user()
    set_avatar(db_session, user, picture_file(color="red"))
    first_version = user.avatar_version
    set_avatar(db_session, user, picture_file(color="blue"))
    assert user.avatar_version != first_version
    assert get_avatar(db_session, user, first_version) is None
    assert get_avatar(db_session, user, user.avatar_version)
    assert len(db_session.exec(select(UserAvatar)).all()) == 1


def test_broken_file_keeps_the_current_avatar(db_session, make_user):
    user = make_user()
    set_avatar(db_session, user, picture_file())
    version = user.avatar_version
    with pytest.raises(InvalidAvatarError):
        set_avatar(db_session, user, b"hong")
    assert get_avatar(db_session, user, version)


def test_removing_avatar_deletes_the_picture(db_session, make_user):
    user = make_user()
    remove_avatar(db_session, user)
    set_avatar(db_session, user, picture_file())
    remove_avatar(db_session, user)
    assert user.avatar_version is None
    assert db_session.exec(select(UserAvatar)).all() == []


def test_deleting_the_account_deletes_the_picture(db_session, make_user):
    make_user("admin@example.com")
    admin = grant_admin(db_session, "admin@example.com")
    user = make_user()
    set_avatar(db_session, user, picture_file())
    delete_account(db_session, admin, user.id)
    db_session.expire_all()
    assert db_session.exec(select(UserAvatar)).all() == []
