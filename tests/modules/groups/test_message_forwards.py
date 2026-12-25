"""Chuyển tiếp tin sang cuộc trò chuyện khác (ADR-0041)."""

from io import BytesIO

import pytest
from PIL import Image

from stoa_keep.modules.groups import conversations, service


@pytest.fixture
def viet(logged_in_client):
    return logged_in_client.user


@pytest.fixture
def lan(make_user):
    return make_user("lan@example.com")


@pytest.fixture
def group_id(db_session, viet, lan) -> int:
    group_id = service.create_group(db_session, viet.id, "Nhà mình").id
    service.add_members(db_session, viet.id, group_id, [lan.id], None)
    return group_id


@pytest.fixture
def work_id(db_session, viet) -> int:
    return service.create_group(db_session, viet.id, "Công ty").id


def last_message(session, viewer, group_id):
    return service.read_older_messages(session, viewer.id, group_id, 10**9).messages[-1]


def picture_file() -> bytes:
    file = BytesIO()
    Image.new("RGB", (60, 40), "red").save(file, "PNG")
    return file.getvalue()


def test_forward_copies_text_and_image_without_naming_the_author(
    db_session, viet, lan, group_id, work_id
):
    source = service.send_message(db_session, lan.id, group_id, "Xem này @viet", picture_file())
    service.forward_message(db_session, viet.id, group_id, source.id, work_id)
    copy = last_message(db_session, viet, work_id)
    assert (copy.body, copy.author_id, copy.is_forwarded) == ("Xem này @viet", viet.id, True)
    assert not copy.mentions_me
    service.delete_message(db_session, lan.id, group_id, source.id)
    assert service.get_image(db_session, viet.id, work_id, copy.image.id).content


def test_forwarded_message_cannot_be_edited(db_session, viet, group_id, work_id):
    source = service.send_message(db_session, viet.id, group_id, "Nguyên văn")
    copy = service.forward_message(db_session, viet.id, group_id, source.id, work_id)
    with pytest.raises(service.MessageNotEditedError):
        service.edit_message(db_session, viet.id, work_id, copy.id, "Bịa thêm")


def test_cannot_forward_from_or_to_a_group_one_is_not_in(db_session, viet, lan, group_id, work_id):
    message = service.send_message(db_session, viet.id, work_id, "Chuyện công ty")
    with pytest.raises(service.GroupNotFoundError):
        service.forward_message(db_session, lan.id, work_id, message.id, group_id)
    shared = service.send_message(db_session, viet.id, group_id, "Chuyện nhà")
    with pytest.raises(service.GroupNotFoundError):
        service.forward_message(db_session, lan.id, group_id, shared.id, work_id)


def test_unshared_history_cannot_be_forwarded(db_session, make_user, viet, group_id):
    secret = service.send_message(db_session, viet.id, group_id, "Trước khi Minh vào")
    minh = make_user("minh@example.com")
    service.add_members(db_session, viet.id, group_id, [minh.id], 0)
    with pytest.raises(service.MessageNotFoundError):
        service.forward_message(db_session, minh.id, group_id, secret.id, group_id)


def test_choosing_where_to_forward(db_session, logged_in_client, viet, lan, group_id, work_id):
    message = service.send_message(db_session, viet.id, group_id, "Gửi giúp")
    address = f"/groups/{group_id}/partials/messages/{message.id}/forward"
    choices = logged_in_client.get(address).text
    assert "Công ty" in choices and "Nhà mình" in choices
    choices = logged_in_client.get(address, params={"find": "lan"}).text
    assert f'name="to_user" value="{lan.id}"' in choices and "Công ty" not in choices

    assert logged_in_client.post(address, data={"to_user": lan.id}).status_code == 204
    chat_id = conversations.open_direct_chat(db_session, viet.id, lan.id)
    assert last_message(db_session, lan, chat_id).body == "Gửi giúp"
    assert "Đã chuyển tiếp" in logged_in_client.get(f"/groups/{chat_id}").text


def test_forwarding_counts_towards_the_sending_limit(
    db_session, logged_in_client, viet, group_id, work_id
):
    for _ in range(20):
        message = service.send_message(db_session, viet.id, group_id, "Tin")
    answer = logged_in_client.post(
        f"/groups/{group_id}/partials/messages/{message.id}/forward", data={"to_group": work_id}
    )
    assert answer.status_code == 400 and "hơi nhanh" in answer.text
