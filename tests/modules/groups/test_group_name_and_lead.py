from datetime import UTC, datetime, timedelta

import pytest

from stoa_keep.modules.groups import conversations, service

NOON = datetime(2026, 12, 23, 5, tzinfo=UTC)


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
def group_id(db_session, lead, lan, minh) -> int:
    group_id = service.create_group(db_session, lead.id, "Nhà mình").id
    service.add_members(db_session, lead.id, group_id, [lan.id, minh.id], None)
    return group_id


def last_line(session, viewer, group_id):
    message = service.read_older_messages(session, viewer.id, group_id, 10**9).messages[-1]
    return "".join(map(str, message.body_parts))


def lead_id(session, viewer, group_id):
    [lead] = [m for m in service.list_members(session, viewer.id, group_id) if m.is_lead]
    return lead.user_id


def test_any_member_renames_the_group_and_everyone_sees_who(db_session, lead, lan, group_id):
    service.rename_group(db_session, lan.id, group_id, "  Đi   Đà Lạt ")

    assert service.get_group(db_session, lead.id, group_id).name == "Đi Đà Lạt"
    assert last_line(db_session, lead, group_id) == "lan đã đổi tên nhóm thành Đi Đà Lạt"


def test_saving_the_same_name_adds_no_line(db_session, lead, group_id):
    revision = service.get_group(db_session, lead.id, group_id).last_revision
    service.rename_group(db_session, lead.id, group_id, "Nhà mình")
    assert service.get_group(db_session, lead.id, group_id).last_revision == revision


def test_renaming_is_limited_per_minute(db_session, lead, group_id):
    for number in range(20):
        service.rename_group(db_session, lead.id, group_id, f"Tên {number}", now=NOON)
    with pytest.raises(service.InvalidGroupNameError, match="hơi nhanh"):
        service.rename_group(db_session, lead.id, group_id, "Tên khác", now=NOON)
    later = NOON + timedelta(minutes=2)
    service.rename_group(db_session, lead.id, group_id, "Tên khác", now=later)


def test_direct_chat_cannot_be_renamed(db_session, lead, lan):
    chat_id = conversations.open_direct_chat(db_session, lead.id, lan.id)
    with pytest.raises(service.GroupNotFoundError):
        service.rename_group(db_session, lead.id, chat_id, "Tên khác")


def test_lead_hands_over_the_role_and_stays(db_session, lead, lan, minh, group_id):
    service.transfer_lead(db_session, lead.id, group_id, minh.id)

    assert lead_id(db_session, lead, group_id) == minh.id
    assert last_line(db_session, minh, group_id) == (
        f"{lead.shown_name} đã trao vai trò trưởng nhóm cho bạn"
    )
    with pytest.raises(service.GroupLeadRequiredError):
        service.remove_member(db_session, lead.id, group_id, lan.id)
    service.transfer_lead(db_session, minh.id, group_id, lan.id)
    assert lead_id(db_session, lead, group_id) == lan.id


def test_earliest_member_leads_again_after_the_chosen_lead_leaves(db_session, lead, minh, group_id):
    service.transfer_lead(db_session, lead.id, group_id, minh.id)
    service.remove_member(db_session, minh.id, group_id, minh.id)

    assert lead_id(db_session, lead, group_id) == lead.id
    assert last_line(db_session, lead, group_id) == "minh đã rời nhóm. Trưởng nhóm mới là bạn"


def test_only_the_lead_hands_over_and_only_to_a_member(
    db_session, lead, lan, minh, make_user, group_id
):
    with pytest.raises(service.GroupLeadRequiredError):
        service.transfer_lead(db_session, lan.id, group_id, minh.id)
    with pytest.raises(service.MemberNotFoundError):
        service.transfer_lead(db_session, lead.id, group_id, make_user("huong@example.com").id)


def test_rename_form_explains_a_missing_name_and_updates_open_chats(
    logged_in_client, db_session, lan, group_id
):
    problem = logged_in_client.post(f"/groups/{group_id}/name", data={"name": " "})
    assert problem.status_code == 400
    assert "Bạn chưa đặt tên nhóm" in problem.text

    before = service.get_group(db_session, lan.id, group_id).last_revision
    logged_in_client.post(f"/groups/{group_id}/name", data={"name": "Đi Đà Lạt"})
    changes = logged_in_client.get(f"/groups/{group_id}/partials/changes?after={before}").text
    assert '<h2 id="conversation-name" hx-swap-oob="true">Đi Đà Lạt</h2>' in changes


def test_handing_over_from_the_page_hides_the_lead_tools(logged_in_client, lan, group_id):
    page = logged_in_client.post(f"/groups/{group_id}/lead", data={"user_id": lan.id}).text
    assert "Chuyển trưởng nhóm" not in page
    assert "Thêm người" not in page
