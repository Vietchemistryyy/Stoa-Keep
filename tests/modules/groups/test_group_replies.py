import pytest

from stoa_keep.modules.groups import conversations, service


@pytest.fixture
def lead(logged_in_client):
    return logged_in_client.user


@pytest.fixture
def lan(make_user):
    return make_user("lan@example.com")


@pytest.fixture
def minh(make_user):
    return make_user("minh@example.com")


@pytest.fixture
def group_id(db_session, lead, lan) -> int:
    group_id = service.create_group(db_session, lead.id, "Nhà mình").id
    service.add_members(db_session, lead.id, group_id, [lan.id], None)
    return group_id


def last_message(session, viewer, group_id):
    return service.read_older_messages(session, viewer.id, group_id, 10**9).messages[-1]


def unread_details(session, viewer):
    return [item.detail for item in conversations.unread_notifications(session, viewer)]


def test_reply_quotes_the_original_message(db_session, lead, lan, group_id):
    original = service.send_message(db_session, lan.id, group_id, "Mấy giờ ăn :yêu:")
    service.send_message(db_session, lead.id, group_id, "7 giờ", reply_to_id=original.id)

    reply = last_message(db_session, lead, group_id)
    assert reply.is_reply
    assert reply.quote.id == original.id
    assert reply.quote.author_name == "lan"
    assert reply.quote.body_parts[0] == "Mấy giờ ăn "


def test_author_of_the_original_is_told_like_a_mention(db_session, lead, lan, group_id):
    original = service.send_message(db_session, lan.id, group_id, "Mấy giờ ăn")
    service.read_latest_messages(db_session, lan.id, group_id, original.created_revision)
    service.send_message(db_session, lead.id, group_id, "7 giờ", reply_to_id=original.id)

    assert unread_details(db_session, lan) == ["Có người nhắc tới bạn, 1 tin chưa đọc"]
    assert last_message(db_session, lan, group_id).mentions_me


def test_replying_to_oneself_or_in_a_direct_chat_mentions_nobody(db_session, lead, lan, group_id):
    own = service.send_message(db_session, lead.id, group_id, "Ăn gì")
    service.send_message(db_session, lead.id, group_id, "Ăn phở", reply_to_id=own.id)
    assert not last_message(db_session, lead, group_id).mentions_me

    chat_id = conversations.open_direct_chat(db_session, lead.id, lan.id)
    question = service.send_message(db_session, lan.id, chat_id, "Rảnh không")
    service.send_message(db_session, lead.id, chat_id, "Rảnh", reply_to_id=question.id)
    answer = last_message(db_session, lan, chat_id)
    assert answer.quote and not answer.mentions_me


def test_deleting_the_original_removes_the_quote_on_open_pages(
    logged_in_client, db_session, lead, group_id
):
    original = service.send_message(db_session, lead.id, group_id, "Mật khẩu wifi")
    reply = service.send_message(db_session, lead.id, group_id, "Ok", reply_to_id=original.id)
    service.delete_message(db_session, lead.id, group_id, original.id)

    message = last_message(db_session, lead, group_id)
    assert message.is_reply and message.quote is None and message.about_message_id is None
    page = logged_in_client.get(f"/groups/{group_id}").text
    assert "Mật khẩu wifi" not in page and "Tin gốc không còn xem được" in page
    changes = logged_in_client.get(
        f"/groups/{group_id}/partials/changes?after={reply.created_revision}"
    ).text
    assert f"innerHTML:[data-quotes='{original.id}']" in changes


def test_quote_of_unshared_history_stays_hidden_from_new_member(db_session, lead, minh, group_id):
    original = service.send_message(db_session, lead.id, group_id, "Quà bí mật cho Minh")
    service.add_members(db_session, lead.id, group_id, [minh.id], 0)
    service.send_message(db_session, lead.id, group_id, "Xong rồi", reply_to_id=original.id)

    reply = last_message(db_session, minh, group_id)
    assert reply.is_reply and reply.quote is None
    with pytest.raises(service.MessageNotSentError, match="không còn nữa"):
        service.send_message(db_session, minh.id, group_id, "Gì vậy", reply_to_id=original.id)


def test_cannot_reply_to_a_message_of_another_group_or_an_activity_line(db_session, lead, group_id):
    other_group_id = service.create_group(db_session, lead.id, "Nhóm khác").id
    elsewhere = service.send_message(db_session, lead.id, other_group_id, "Ở nơi khác")
    activity_line = service.read_older_messages(db_session, lead.id, group_id, 10**9).messages[0]
    for message_id in (elsewhere.id, activity_line.id):
        with pytest.raises(service.MessageNotSentError):
            service.send_message(db_session, lead.id, group_id, "Hả", reply_to_id=message_id)


def test_replying_works_without_javascript(logged_in_client, db_session, lan, group_id):
    original = service.send_message(db_session, lan.id, group_id, "Mấy giờ <ăn>")
    page = logged_in_client.get(f"/groups/{group_id}?reply_to={original.id}").text
    assert f'name="reply_to" autocomplete="off" value="{original.id}"' in page

    page = logged_in_client.post(
        f"/groups/{group_id}/messages", data={"message": "7 giờ", "reply_to": original.id}
    ).text
    assert f'data-quotes="{original.id}"' in page
    assert "Mấy giờ &lt;ăn&gt;" in page
    assert 'name="reply_to" autocomplete="off" value=""' in page
