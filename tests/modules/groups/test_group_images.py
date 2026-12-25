from io import BytesIO

import pytest
from PIL import Image
from sqlmodel import select

from stoa_keep.core.pictures import InvalidPictureError
from stoa_keep.modules.groups import service
from stoa_keep.modules.groups.images import PreparedImage, prepare_group_image
from stoa_keep.modules.groups.models import GroupImage


def picture_file(size=(60, 40), file_format="PNG", mode="RGB", **options) -> bytes:
    file = BytesIO()
    Image.new(mode, size, 0).save(file, file_format, **options)
    return file.getvalue()


def gif_file(size=(60, 40), frame_count=3, **options) -> bytes:
    frames = [Image.new("L", size, number % 256) for number in range(frame_count)]
    file = BytesIO()
    frames[0].save(file, "GIF", save_all=True, append_images=frames[1:], **options)
    return file.getvalue()


@pytest.fixture
def user(make_user):
    return make_user()


@pytest.fixture
def group_id(db_session, user) -> int:
    return service.create_group(db_session, user.id, "Nhà mình").id


# ---------- Chuẩn bị ảnh ----------


def test_photo_is_shrunk_and_loses_metadata():
    exif = Image.Exif()
    exif[0x010F] = "Hang-may-anh"
    image = prepare_group_image(picture_file((2560, 1920), "JPEG", exif=exif))
    assert (image.content_type, image.width, image.height) == ("image/webp", 1280, 960)
    assert b"Hang-may-anh" not in image.content


def test_transparent_picture_stays_transparent():
    image = prepare_group_image(picture_file(mode="RGBA"))
    assert Image.open(BytesIO(image.content)).convert("RGBA").getpixel((5, 5))[3] == 0


def test_gif_keeps_its_animation():
    image = prepare_group_image(gif_file())
    assert (image.content_type, image.width, image.height) == ("image/gif", 60, 40)
    assert Image.open(BytesIO(image.content)).n_frames == 3


@pytest.mark.parametrize(
    ("content", "reason"),
    [
        (gif_file((801, 10)), "tối đa 800 x 800"),
        (gif_file((8, 8), frame_count=301), "tối đa 300 khung hình"),
        (gif_file() + b"x" * 500 * 1024, "nặng 501 KB, tối đa 500 KB"),
        (picture_file() + b"x" * 2 * 1024 * 1024, "nặng 2,0 MB, tối đa 500 KB"),
        (picture_file((5000, 5000), mode="1"), "tối đa 12,5 triệu điểm ảnh"),
        (b"<svg xmlns='http://www.w3.org/2000/svg'/>", "JPEG, PNG, WebP hoặc GIF"),
        (gif_file()[:40], "Không đọc được ảnh này"),
        (b"", "Không đọc được ảnh này"),
    ],
    ids=["gif lớn", "gif dài", "gif nặng", "ảnh nặng", "quá nhiều điểm", "svg", "gif hỏng", "rỗng"],
)
def test_unsuitable_files_are_refused(content, reason):
    with pytest.raises(InvalidPictureError, match=reason):
        prepare_group_image(content)


# ---------- Gửi, tải và xóa ----------


def test_message_can_be_only_an_image(db_session, user, group_id):
    service.send_message(db_session, user.id, group_id, " ", picture_file())
    [*_, message] = service.list_changes(db_session, user.id, group_id, 0).new_messages
    assert message.body == ""
    assert (message.image.width, message.image.height) == (60, 40)


def test_deleting_the_message_deletes_the_image(db_session, user, group_id):
    message = service.send_message(db_session, user.id, group_id, "Ảnh", picture_file())
    service.delete_message(db_session, user.id, group_id, message.id)
    assert db_session.exec(select(GroupImage)).all() == []


def test_image_is_only_for_members_of_its_own_group(db_session, user, group_id, make_user):
    service.send_message(db_session, user.id, group_id, "", picture_file())
    image_id = service.list_changes(db_session, user.id, group_id, 0).new_messages[-1].image.id
    assert service.get_image(db_session, user.id, group_id, image_id).content_type == "image/webp"

    # Người ngoài có nhóm riêng cũng không mượn được đường dẫn của nhóm mình để lấy ảnh nhóm khác
    outsider = make_user("nguoi-ngoai@example.com")
    own_group_id = service.create_group(db_session, outsider.id, "Nhóm riêng").id
    with pytest.raises(service.GroupNotFoundError):
        service.get_image(db_session, outsider.id, group_id, image_id)
    with pytest.raises(service.MessageNotFoundError):
        service.get_image(db_session, outsider.id, own_group_id, image_id)


def test_image_storage_is_limited_per_user_and_for_the_whole_app(
    db_session, user, group_id, make_user, monkeypatch
):
    def make_images_take(megabytes: int) -> None:
        """Ghi khống dung lượng của ảnh đầu tiên, để không phải tạo ảnh nặng thật."""
        db_session.exec(select(GroupImage)).first().byte_size = megabytes * 1024 * 1024
        db_session.commit()

    tiny_image = PreparedImage(b"x", "image/webp", 1, 1)
    monkeypatch.setattr(service, "prepare_group_image", lambda content: tiny_image)
    service.send_message(db_session, user.id, group_id, "", b"x")
    make_images_take(30)
    with pytest.raises(service.MessageNotSentError, match="30 MB"):
        service.send_message(db_session, user.id, group_id, "", b"x")
    service.send_message(db_session, user.id, group_id, "Tin chữ vẫn gửi được")

    friend = make_user("ban@example.com")
    service.add_members(db_session, user.id, group_id, [friend.id], None)
    service.send_message(db_session, friend.id, group_id, "", b"x")
    make_images_take(300)
    with pytest.raises(service.MessageNotSentError, match="Kho ảnh chung"):
        service.send_message(db_session, friend.id, group_id, "", b"x")


def test_image_is_sent_and_shown_through_the_page(logged_in_client, db_session):
    group_id = service.create_group(db_session, logged_in_client.user.id, "Nhà mình").id
    page = logged_in_client.post(
        f"/groups/{group_id}/messages", files={"image": ("tep.gif", gif_file())}
    )
    image_url = page.text.split('class="message-image"')[0].rpartition('href="')[2].split('"')[0]
    image = logged_in_client.get(image_url)
    assert image.headers["content-type"] == "image/gif"
    assert "private" in image.headers["cache-control"]

    problem = logged_in_client.post(
        f"/groups/{group_id}/partials/changes",
        data={"after": 0},
        files={"image": ("tep.png", b"<html>")},
    )
    assert problem.status_code == 400 and "Không đọc được ảnh này" in problem.text


def test_photos_open_in_place_instead_of_a_new_tab(logged_in_client, db_session):
    user_id = logged_in_client.user.id
    group_id = service.create_group(db_session, user_id, "Nhà mình").id
    service.send_message(db_session, user_id, group_id, "", picture_file())
    image_id = service.list_changes(db_session, user_id, group_id, 0).new_messages[-1].image.id
    for address in (
        f"/groups/{group_id}",
        f"/groups/{group_id}/partials/window",
        f"/groups/{group_id}/photos",
    ):
        page = logged_in_client.get(address).text
        link = page.split(f'<a href="/groups/{group_id}/images/{image_id}"')[1].split(">")[0]
        assert "data-opens-photo=" in link and "target=" not in link
    assert "photo-viewer.js" in page
