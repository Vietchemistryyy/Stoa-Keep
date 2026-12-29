"""File xuất phải đủ dữ liệu của chủ tài khoản và không có gì của người khác (CORE-04, ADR-0024)."""

import csv
import json
from datetime import UTC, date, datetime
from io import BytesIO, StringIO
from zipfile import ZipFile

import pytest
from PIL import Image
from sqlmodel import SQLModel

from stoa_keep.core.data_export import write_export
from stoa_keep.core.money import Money
from stoa_keep.core.profiles import save_profile
from stoa_keep.modules.expenses import service as expenses
from stoa_keep.modules.feedback import service as feedback
from stoa_keep.modules.feedback.schemas import FeedbackDraft
from stoa_keep.modules.groups import conversations, friends
from stoa_keep.modules.groups import expense_service as group_expenses
from stoa_keep.modules.groups import service as groups
from stoa_keep.modules.reflection.models import ReflectionEntry
from stoa_keep.modules.schedule import event_service as events
from stoa_keep.modules.schedule import service as schedule
from stoa_keep.modules.schedule.models import ScheduleEventException
from stoa_keep.modules.schedule.schemas import EventDraft, Recurrence, TaskDraft

# Mọi bảng trong database -> tên trong file xuất, hoặc None kèm lý do không xuất
EXPORTED_AS = {
    "user": "account",
    "user_avatar": "account",
    "user_bank_account": "account",
    "expense_category": "expense_categories",
    "expense": "expenses",
    "reflection_entry": "reflections",
    "schedule_task": "tasks",
    "schedule_event": "events",
    "schedule_event_exception": "event_changes",
    "feedback_message": "feedback",
    "user_group": "conversations",
    "group_membership": "conversations",
    "friendship": "friends",
    "user_block": "blocked_people",
    "group_message": "sent_messages",
    "group_image": "sent_messages",
    "group_avatar": "conversations",
    "shared_emoji": "added_emoji",
    "group_emoji": None,  # bảng cũ, nội dung đã chuyển sang shared_emoji
    "group_expense": "group_expenses",
    "group_expense_share": "group_expenses",
    "group_activity_person": None,  # dòng báo của nhóm, không phải nội dung người này viết
    "group_message_mention": None,  # tên người khác; tin của mình đã có đủ chữ
    "group_link_preview": None,  # lấy từ trang ngoài; tin của mình đã có link
    "message_reaction": None,  # không có nghĩa khi thiếu tin của người khác
    "push_device": None,  # khóa của trình duyệt, chỉ có nghĩa với app
    "user_session": None,  # bảo mật
    "login_attempt_counter": None,  # bảo mật
    "people_search_miss": None,  # chỉ có HMAC để đếm số lần tìm hụt
    "pending_signup": None,  # chưa thành tài khoản
    "admin_action": None,  # nhật ký quản trị của app
    "site_settings": None,  # cấu hình chung
    "scene_theme_setting": None,  # cấu hình chung
    "scene_theme_choice": None,  # cấu hình chung
}


@pytest.fixture
def user(make_user):
    return make_user()


@pytest.fixture
def lan(make_user):
    return make_user("lan@example.com")


@pytest.fixture
def picture() -> bytes:
    file = BytesIO()
    Image.new("RGB", (8, 8), "red").save(file, "PNG")
    return file.getvalue()


@pytest.fixture
def export(db_session):
    """Hàm xuất dữ liệu của một user và mở file zip vừa tạo."""

    def _export(user) -> ZipFile:
        file = BytesIO()
        write_export(db_session, user, file, now=datetime(2026, 12, 24, 1, tzinfo=UTC))
        return ZipFile(file)

    return _export


def read_json(archive: ZipFile) -> dict:
    return json.loads(archive.read("du-lieu.json"))


def read_csv(archive: ZipFile, name: str) -> list[dict[str, str]]:
    return list(csv.DictReader(StringIO(archive.read(f"csv/{name}.csv").decode("utf-8-sig"))))


def everything_in(archive: ZipFile) -> str:
    """Mọi chữ trong file, kể cả tên file, để tìm thứ không được có."""
    texts = [archive.read(name).decode() for name in archive.namelist() if "anh/" not in name]
    return "\n".join([*archive.namelist(), *texts])


def add_expense(db_session, user, note: str, amount: Money | None = None) -> None:
    category = expenses.list_categories(db_session, user.id)[0]
    draft = expenses.ExpenseDraft(
        category_id=category.id,
        amount=amount or Money(50_000, "VND"),
        note=note,
        spent_on=date(2026, 12, 16),
    )
    expenses.create_expense(db_session, user, draft)


def test_every_table_is_exported_or_deliberately_left_out(export, user):
    exported = read_json(export(user)).keys() - {"exported_at"}
    assert SQLModel.metadata.tables.keys() == EXPORTED_AS.keys(), (
        "Bảng mới: thêm ExportTable, hoặc ghi lý do không xuất vào EXPORTED_AS"
    )
    assert exported == {name for name in EXPORTED_AS.values() if name}


def test_personal_records_are_exported(db_session, export, user, picture):
    save_profile(db_session, user, "Quốc Việt", picture, False)
    add_expense(db_session, user, "Phở bò")
    add_expense(db_session, user, "Sách", Money(1_234_50, "USD"))
    entries = [
        ReflectionEntry(user_id=user.id, entry_date=date(2026, 12, 16), did_well="Dậy sớm", mood=4),
        ReflectionEntry(user_id=user.id, entry_date=date(2026, 12, 17), did_well=" "),
    ]
    db_session.add_all(entries)
    schedule.create_task(db_session, user.id, TaskDraft(title="Mua sữa"))
    event = events.create_event(
        db_session,
        user,
        EventDraft(
            title="Chạy bộ",
            first_day=date(2026, 12, 16),
            last_day=date(2026, 12, 16),
            recurrence=Recurrence(frequency="daily"),
        ),
    )
    cancelled = ScheduleEventException(
        event_id=event.id, original_date=date(2026, 12, 18), is_cancelled=True
    )
    db_session.add(cancelled)
    feedback.send_feedback(db_session, user.id, FeedbackDraft(kind="idea", content="Thêm ví"))
    db_session.commit()

    archive = export(user)
    data = read_json(archive)
    assert data["exported_at"] == "2026-12-24T08:00:00+07:00"
    assert (data["account"][0]["email"], data["account"][0]["display_name"]) == (
        "viet@example.com",
        "Quốc Việt",
    )
    assert Image.open(BytesIO(archive.read(data["account"][0]["avatar_file"]))).format == "WEBP"
    assert [(row["amount"], row["currency"], row["note"]) for row in data["expenses"]] == [
        ("50000", "VND", "Phở bò"),
        ("1234.50", "USD", "Sách"),
    ]
    # Ngày mở ra rồi để trống thì không tính là có bài
    assert [(row["entry_date"], row["did_well"]) for row in data["reflections"]] == [
        ("2026-12-16", "Dậy sớm")
    ]
    assert data["tasks"][0]["title"] == "Mua sữa"
    assert data["events"][0]["recurrence_rule"].startswith("FREQ=DAILY")
    assert data["event_changes"][0]["event_id"] == data["events"][0]["event_id"]
    assert data["feedback"][0]["content"] == "Thêm ví"
    assert read_csv(archive, "chi-tieu")[0]["Ghi chú"] == "Phở bò"


def test_other_peoples_personal_records_are_not_exported(db_session, export, user, lan, picture):
    save_profile(db_session, lan, "ten-cua-lan", picture, False)
    add_expense(db_session, lan, "bi-mat")
    db_session.add(
        ReflectionEntry(user_id=lan.id, entry_date=date(2026, 12, 16), free_text="bi-mat")
    )
    schedule.create_task(db_session, lan.id, TaskDraft(title="bi-mat"))
    event = events.create_event(
        db_session,
        lan,
        EventDraft(title="bi-mat", first_day=date(2026, 12, 16), last_day=date(2026, 12, 16)),
    )
    db_session.add(
        ScheduleEventException(
            event_id=event.id,
            original_date=date(2026, 12, 16),
            is_cancelled=False,
            title="bi-mat",
            start_date=date(2026, 12, 17),
            end_date=date(2026, 12, 17),
        )
    )
    feedback.send_feedback(db_session, lan.id, FeedbackDraft(kind="idea", content="bi-mat"))
    group_id = groups.create_group(db_session, lan.id, "bi-mat").id
    groups.send_message(db_session, lan.id, group_id, "bi-mat", picture)
    groups.add_emoji(db_session, lan.id, "bi-mat", picture)
    db_session.commit()

    archive = export(user)
    text = everything_in(archive)
    assert "bi-mat" not in text
    assert "lan" not in {row["display_name"] for row in read_json(archive)["account"]}
    assert "ten-cua-lan" not in text
    assert "anh/" not in "".join(archive.namelist())


def test_shared_group_exports_only_my_own_part(db_session, export, user, lan, picture):
    group_id = groups.create_group(db_session, user.id, "Nhà mình").id
    groups.add_members(db_session, user.id, group_id, [lan.id], None)
    groups.send_message(db_session, user.id, group_id, "Tối nay ăn gì", picture)
    unwanted = groups.send_message(db_session, user.id, group_id, "gui-nham", None)
    groups.delete_message(db_session, user.id, group_id, unwanted.id)
    groups.send_message(db_session, lan.id, group_id, "tin-cua-lan", picture)
    groups.add_emoji(db_session, user.id, "meo", picture)

    def record(payer, participants, description):
        draft = group_expenses.SharedExpenseDraft(
            Money(90_000, "VND"),
            description,
            frozenset(person.id for person in participants),
        )
        group_expenses.record_expense(db_session, payer, group_id, draft)

    record(user, [user, lan], "Ăn lẩu")
    record(lan, [user, lan], "Đi chợ")
    record(lan, [lan], "khoan-rieng-cua-lan")

    archive = export(user)
    data = read_json(archive)
    assert [row["name"] for row in data["conversations"]] == ["Nhà mình"]
    [message] = data["sent_messages"]
    assert (message["conversation"], message["body"]) == ("Nhà mình", "Tối nay ăn gì")
    images = [name for name in archive.namelist() if name.startswith("anh/")]
    assert sorted(images) == sorted([message["image_file"], data["added_emoji"][0]["image_file"]])
    assert [
        (row["description"], row["amount"], row["is_paid_by_me"], row["own_share"])
        for row in data["group_expenses"]
    ] == [("Ăn lẩu", "90000", True, "45000"), ("Đi chợ", "90000", False, "45000")]
    text = everything_in(archive)
    for secret in ("tin-cua-lan", "gui-nham", "khoan-rieng-cua-lan", "lan@example.com"):
        assert secret not in text


def test_only_the_group_avatar_i_set_is_exported(db_session, export, user, lan, picture):
    mine, by_lan = (groups.create_group(db_session, user.id, name).id for name in ("Một", "Hai"))
    groups.add_members(db_session, user.id, by_lan, [lan.id], None)
    groups.change_group_avatar(db_session, user.id, mine, picture)
    groups.change_group_avatar(db_session, lan.id, by_lan, picture)
    archive = export(user)
    files = {row["name"]: row["own_avatar_file"] for row in read_json(archive)["conversations"]}
    assert files == {"Một": f"anh/nhom/{mine}.webp", "Hai": None}
    assert [name for name in archive.namelist() if name.startswith("anh/")] == [files["Một"]]


def test_own_messages_stay_after_leaving_but_group_name_does_not(db_session, export, user, lan):
    group_id = groups.create_group(db_session, lan.id, "Nhóm cũ").id
    groups.add_members(db_session, lan.id, group_id, [user.id], None)
    groups.send_message(db_session, user.id, group_id, "Chào cả nhà", None)
    groups.remove_member(db_session, user.id, group_id, user.id)
    archive = export(user)
    [message] = read_json(archive)["sent_messages"]
    assert (message["conversation"], message["body"]) == (None, "Chào cả nhà")
    assert "Nhóm cũ" not in everything_in(archive)


def test_direct_chat_opened_by_someone_else_is_not_revealed(db_session, export, user, lan):
    chat_id = conversations.open_direct_chat(db_session, lan.id, user.id)
    assert read_json(export(user))["conversations"] == []
    groups.send_message(db_session, lan.id, chat_id, "tin-cua-lan", None)
    archive = export(user)
    assert [row["name"] for row in read_json(archive)["conversations"]] == ["lan"]
    assert "tin-cua-lan" not in everything_in(archive)


def test_only_people_i_blocked_are_exported(db_session, export, user, lan, make_user):
    minh = make_user("minh@example.com")
    friends.block_person(db_session, user.id, lan.id)
    friends.block_person(db_session, minh.id, user.id)
    archive = export(user)
    assert [row["name"] for row in read_json(archive)["blocked_people"]] == [lan.shown_name]


def test_friends_and_requests_are_exported_by_name_only(db_session, export, user, lan, make_user):
    minh = make_user("minh@example.com")
    friends.send_friend_request(db_session, user.id, lan.id)
    friends.accept_friend_request(db_session, lan.id, user.id)
    friends.send_friend_request(db_session, minh.id, user.id)
    friends.send_friend_request(db_session, minh.id, lan.id)
    archive = export(user)
    assert [
        (row["name"], row["is_requested_by_me"], row["accepted_at"] is not None)
        for row in read_json(archive)["friends"]
    ] == [("lan", True, True), ("minh", False, False)]
    assert "lan@example.com" not in everything_in(archive)


@pytest.mark.parametrize("note", ["=1+1", "+84 90", "- sữa", "@lan"])
def test_csv_text_cannot_run_as_a_formula(db_session, export, user, note):
    add_expense(db_session, user, note)
    archive = export(user)
    assert read_csv(archive, "chi-tieu")[0]["Ghi chú"] == f"'{note}"
    assert read_json(archive)["expenses"][0]["note"] == note


def test_text_with_line_breaks_and_quotes_survives_csv(db_session, export, user):
    text = 'Dòng một\nDòng "hai", có phẩy'
    db_session.add(ReflectionEntry(user_id=user.id, entry_date=date(2026, 12, 16), free_text=text))
    db_session.commit()
    archive = export(user)
    assert archive.read("csv/suy-ngam.csv").startswith(b"\xef\xbb\xbf")
    assert read_csv(archive, "suy-ngam")[0]["Viết tự do"] == text


def test_password_is_not_exported(export, user):
    text = everything_in(export(user))
    assert user.password_hash not in text
    assert "password" not in text
