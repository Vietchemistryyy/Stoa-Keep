from datetime import UTC, datetime, timedelta

import pytest
from sqlmodel import select

from stoa_keep.modules.groups import conversations, service
from stoa_keep.modules.groups.models import GroupMembership, GroupMessage, UserGroup

NOON = datetime(2026, 12, 23, 5, tzinfo=UTC)


@pytest.fixture
def lead(make_user):
    return make_user("truong-nhom@example.com")


@pytest.fixture
def member(make_user):
    return make_user("thanh-vien@example.com")


@pytest.fixture
def group_id(db_session, lead, member) -> int:
    group_id = service.create_group(db_session, lead.id, "  Nhà   mình ").id
    service.add_members(db_session, lead.id, group_id, [member.id], None)
    return group_id


def member_names(session, user, group_id):
    return [
        (member.name, member.is_lead) for member in service.list_members(session, user.id, group_id)
    ]


def test_creator_leads_the_group_and_name_is_tidied(db_session, lead, member, group_id):
    assert service.get_group(db_session, member.id, group_id).name == "Nhà mình"
    assert member_names(db_session, member, group_id) == [
        ("truong-nhom", True),
        ("thanh-vien", False),
    ]


@pytest.mark.parametrize("name", ["", "  \0 ", "a" * 61])
def test_group_name_must_have_1_to_60_characters(db_session, lead, name):
    with pytest.raises(service.InvalidGroupNameError):
        service.create_group(db_session, lead.id, name)


def test_user_cannot_be_in_more_than_20_groups(db_session, lead, member, group_id):
    for number in range(19):
        service.create_group(db_session, member.id, f"Nhóm {number}")
    with pytest.raises(service.InvalidGroupNameError):
        service.create_group(db_session, member.id, "Nhóm thừa")
    other_group = service.create_group(db_session, lead.id, "Nhóm khác").id
    with pytest.raises(service.MemberNotAddedError):
        service.add_members(db_session, lead.id, other_group, [member.id], None)


def test_only_the_lead_can_add_or_remove_others(db_session, lead, member, group_id, make_user):
    newcomer = make_user("nguoi-moi@example.com")
    with pytest.raises(service.GroupLeadRequiredError):
        service.add_members(db_session, member.id, group_id, [newcomer.id], None)
    with pytest.raises(service.GroupLeadRequiredError):
        service.remove_member(db_session, member.id, group_id, lead.id)
    assert len(service.list_members(db_session, lead.id, group_id)) == 2


def test_adding_unknown_or_existing_member_is_refused(db_session, lead, member, group_id):
    with pytest.raises(service.UnknownEmailError):
        service.find_new_member_by_email(db_session, lead.id, group_id, "khong-co@example.com")
    with pytest.raises(service.MemberNotAddedError):
        service.add_members(db_session, lead.id, group_id, [999], None)
    with pytest.raises(service.MemberNotAddedError):
        service.add_members(db_session, lead.id, group_id, [member.id], None)


def test_group_cannot_have_more_than_30_members(db_session, lead, group_id, make_user, monkeypatch):
    # Băm mật khẩu thật cho 30 tài khoản rất chậm mà test này không cần
    monkeypatch.setattr("stoa_keep.core.users.hash_password", lambda password: "hash")
    for number in range(28):
        newcomer = make_user(f"nguoi-{number}@example.com")
        service.add_members(db_session, lead.id, group_id, [newcomer.id], None)
    extra = make_user("nguoi-thua@example.com")
    with pytest.raises(service.MemberNotAddedError):
        service.add_members(db_session, lead.id, group_id, [extra.id], None)


def test_removed_member_loses_access_but_their_messages_stay(db_session, lead, member, group_id):
    service.send_message(db_session, member.id, group_id, "Chào cả nhà")
    service.remove_member(db_session, lead.id, group_id, member.id)

    actions = [
        lambda: service.get_group(db_session, member.id, group_id),
        lambda: service.list_members(db_session, member.id, group_id),
        lambda: service.read_latest_messages(db_session, member.id, group_id, 1),
        lambda: service.read_older_messages(db_session, member.id, group_id, 100),
        lambda: service.list_changes(db_session, member.id, group_id, 0),
        lambda: service.send_message(db_session, member.id, group_id, "Còn đây"),
    ]
    for action in actions:
        with pytest.raises(service.GroupNotFoundError):
            action()
    assert conversations.list_conversations(db_session, member.id) == []
    page = service.read_latest_messages(db_session, lead.id, group_id, 100)
    assert [message.body for message in page.messages if not message.is_activity] == ["Chào cả nhà"]


def test_longest_standing_member_becomes_lead_when_lead_leaves(db_session, lead, member, group_id):
    service.remove_member(db_session, lead.id, group_id, lead.id)
    assert member_names(db_session, member, group_id) == [("thanh-vien", True)]


def test_group_is_deleted_when_last_member_leaves(db_session, lead, member, group_id):
    service.send_message(db_session, lead.id, group_id, "Tạm biệt")
    service.remove_member(db_session, lead.id, group_id, lead.id)
    service.remove_member(db_session, member.id, group_id, member.id)
    for table in (UserGroup, GroupMembership, GroupMessage):
        assert db_session.exec(select(table)).all() == []


@pytest.mark.parametrize("body", ["", " \r\n ", "\0", "a" * 2001])
def test_message_must_have_1_to_2000_characters(db_session, lead, group_id, body):
    with pytest.raises(service.MessageNotSentError):
        service.send_message(db_session, lead.id, group_id, body)


def test_line_break_from_browser_counts_as_one_character(db_session, lead, group_id):
    body = "a" * 1998 + "\r\nb"
    assert service.send_message(db_session, lead.id, group_id, body).body == "a" * 1998 + "\nb"


def test_user_can_send_20_messages_per_minute(db_session, lead, member, group_id):
    for number in range(20):
        service.send_message(db_session, lead.id, group_id, f"Tin {number}", now=NOON)
    with pytest.raises(service.MessageNotSentError):
        service.send_message(db_session, lead.id, group_id, "Tin thừa", now=NOON)
    service.send_message(db_session, member.id, group_id, "Người khác vẫn gửi được", now=NOON)
    service.send_message(
        db_session, lead.id, group_id, "Một phút sau", now=NOON + timedelta(minutes=1)
    )


def test_changes_contain_only_what_happened_after_the_given_revision(
    db_session, lead, member, group_id
):
    first = service.send_message(db_session, lead.id, group_id, "Tin một")
    revision = service.list_changes(db_session, member.id, group_id, 0).revision
    assert service.list_changes(db_session, member.id, group_id, revision) is None

    service.send_message(db_session, member.id, group_id, "Tin hai")
    short_lived = service.send_message(db_session, lead.id, group_id, "Gửi nhầm")
    service.delete_message(db_session, lead.id, group_id, short_lived.id)
    service.delete_message(db_session, lead.id, group_id, first.id)

    changes = service.list_changes(db_session, member.id, group_id, revision)
    assert [
        (message.body, message.is_mine, message.is_deleted) for message in changes.new_messages
    ] == [("Tin hai", True, False), ("", False, True)]
    assert [(message.id, message.is_deleted) for message in changes.changed_messages] == [
        (first.id, True)
    ]
    assert service.list_changes(db_session, member.id, group_id, changes.revision) is None


def test_changes_do_not_repeat_when_a_sender_account_was_deleted(
    db_session, lead, member, group_id
):
    service.send_message(db_session, member.id, group_id, "Sắp xóa tài khoản")
    db_session.delete(member)
    db_session.commit()
    changes = service.list_changes(db_session, lead.id, group_id, 0)
    assert all(message.is_activity for message in changes.new_messages)
    assert service.list_changes(db_session, lead.id, group_id, changes.revision) is None


def test_deleted_message_leaves_no_text_in_database(db_session, lead, member, group_id):
    message = service.send_message(db_session, lead.id, group_id, "Bí mật")
    with pytest.raises(service.MessageNotFoundError):
        service.delete_message(db_session, member.id, group_id, message.id)
    service.delete_message(db_session, lead.id, group_id, message.id)
    db_session.expire_all()
    assert db_session.get(GroupMessage, message.id).body == ""
    with pytest.raises(service.MessageNotFoundError):
        service.delete_message(db_session, lead.id, group_id, message.id)


def test_unread_count_ignores_own_and_deleted_messages(db_session, lead, member, group_id):
    revision = service.get_group(db_session, member.id, group_id).last_revision
    service.read_latest_messages(db_session, member.id, group_id, revision)
    service.send_message(db_session, member.id, group_id, "Của mình")
    service.send_message(db_session, lead.id, group_id, "Chưa đọc")
    deleted = service.send_message(db_session, lead.id, group_id, "Đã xóa")
    service.delete_message(db_session, lead.id, group_id, deleted.id)

    [summary] = conversations.list_conversations(db_session, member.id)
    assert summary.unread_count == 1
    assert ("Tin chưa đọc", "1") in conversations.home_card(db_session, member).figures

    revision = service.get_group(db_session, member.id, group_id).last_revision
    service.read_latest_messages(db_session, member.id, group_id, revision)
    assert conversations.list_conversations(db_session, member.id)[0].unread_count == 0


def test_older_messages_continue_from_the_first_shown_message(db_session, lead, member, group_id):
    for number in range(60):
        moment = NOON + timedelta(minutes=number)
        service.send_message(db_session, lead.id, group_id, str(number), now=moment)
    revision = service.get_group(db_session, member.id, group_id).last_revision
    latest = service.read_latest_messages(db_session, member.id, group_id, revision)
    assert ([latest.messages[0].body, latest.messages[-1].body], latest.has_older) == (
        ["10", "59"],
        True,
    )
    older = service.read_older_messages(
        db_session, member.id, group_id, before_id=latest.messages[0].id
    )
    assert [message.body for message in older.messages if not message.is_activity] == [
        str(number) for number in range(10)
    ]
    assert not older.has_older


def test_notifications_match_unread_counts_and_skip_read_groups(db_session, lead, member, group_id):
    service.create_group(db_session, member.id, "Nhóm không có tin")
    first = service.send_message(db_session, lead.id, group_id, "Tin một")
    revision = service.get_group(db_session, member.id, group_id).last_revision
    service.read_latest_messages(db_session, member.id, group_id, revision)
    assert conversations.unread_notifications(db_session, member) == []

    # Tin đã đọc mà có cảm xúc mới thì không thành tin chưa đọc
    service.toggle_reaction(db_session, lead.id, group_id, first.id, "thích")
    service.send_message(db_session, member.id, group_id, "Của mình")
    service.send_message(db_session, lead.id, group_id, "Tin hai")
    deleted = service.send_message(db_session, lead.id, group_id, "Tin ba")
    service.delete_message(db_session, lead.id, group_id, deleted.id)
    [notification] = conversations.unread_notifications(db_session, member)
    assert (notification.title, notification.path, notification.count) == (
        "Nhà mình",
        f"/groups/{group_id}",
        1,
    )
    assert conversations.list_conversations(db_session, member.id)[0].unread_count == 1


def test_leaving_a_group_ends_its_notifications(db_session, lead, member, group_id):
    service.send_message(db_session, lead.id, group_id, "Chưa đọc")
    service.remove_member(db_session, member.id, group_id, member.id)
    assert conversations.unread_notifications(db_session, member) == []
