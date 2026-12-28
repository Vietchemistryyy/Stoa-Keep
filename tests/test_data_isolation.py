"""Bằng chứng tự động cho NFR-07 và ADR-0007: user A không đọc, sửa, xóa được dữ liệu của user B.

Cách làm: B có dữ liệu; A đăng nhập và gọi **mọi** route có `{..._id}` trong đường dẫn, bằng id
của B.
Tất cả phải trả 404 (không phải 403, để không lộ rằng bản ghi tồn tại), và dữ liệu của B không đổi.

Thêm route mới có tham số id: khai báo cách lấy id đó trong `ID_PROVIDERS`. Quên khai báo thì
`test_every_id_route_is_covered` đỏ, nên không thể vô tình bỏ sót.
"""

import re
from datetime import date
from io import BytesIO

import pytest
from PIL import Image

from stoa_keep.core.money import Money
from stoa_keep.main import create_app
from stoa_keep.modules.expenses import service as expenses
from stoa_keep.modules.feedback import service as feedback
from stoa_keep.modules.feedback.schemas import FeedbackDraft
from stoa_keep.modules.groups import expense_service as group_expenses
from stoa_keep.modules.groups import friends
from stoa_keep.modules.groups import service as groups
from stoa_keep.modules.schedule import event_service as events
from stoa_keep.modules.schedule import service as schedule
from stoa_keep.modules.schedule.schemas import EventDraft, Recurrence, TaskDraft

SECRET_NOTE = "ghi-chu-bi-mat-cua-B"
SECRET_CATEGORY = "danh-muc-bi-mat-cua-B"
SECRET_TASK = "viec-bi-mat-cua-B"
SECRET_EVENT = "su-kien-bi-mat-cua-B"
SECRET_GROUP = "nhom-bi-mat-cua-B"
SECRET_MESSAGE = "tin-bi-mat-cua-B"
SECRET_FEEDBACK = "gop-y-bi-mat-cua-B"

# tên tham số trong đường dẫn -> hàm lấy id tương ứng từ dữ liệu của B
ID_PROVIDERS = {
    "expense_id": lambda victim_data: victim_data["expense"].id,
    "category_id": lambda victim_data: victim_data["category"].id,
    "user_id": lambda victim_data: victim_data["user"].id,
    "task_id": lambda victim_data: victim_data["task"].id,
    "event_id": lambda victim_data: victim_data["event"].id,
    "group_id": lambda victim_data: victim_data["group_id"],
    "message_id": lambda victim_data: victim_data["message_id"],
    "image_id": lambda victim_data: victim_data["image_id"],
    "emoji_id": lambda victim_data: victim_data["emoji_id"],
    "group_expense_id": lambda victim_data: victim_data["group_expense_id"],
    "feedback_id": lambda victim_data: victim_data["feedback"].id,
}

# Kho emoji là của chung nên ai đăng nhập cũng xem được hình (ADR-0040); xóa thì vẫn được kiểm tra
SHARED_ROUTES = {("GET", "/groups/emoji/{emoji_id}")}

ID_PARAMETER = re.compile(r"{(\w+_id)}")


def id_routes() -> list[tuple[str, str]]:
    """Mọi cặp (method, path) có tham số id, lấy từ OpenAPI schema của app (danh sách đầy đủ mọi
    route đã đăng ký), nên route mới tự được kiểm tra."""
    paths = create_app().openapi()["paths"]
    return [
        (method.upper(), path)
        for path, operations in sorted(paths.items())
        if ID_PARAMETER.search(path)
        for method in sorted(operations)
        if (method.upper(), path) not in SHARED_ROUTES
    ]


@pytest.fixture
def victim_data(db_session, make_user):
    victim = make_user("victim@example.com")
    category = expenses.create_category(db_session, victim.id, SECRET_CATEGORY)
    expense = expenses.create_expense(
        db_session,
        victim,
        expenses.ExpenseDraft(
            category_id=category.id,
            amount=Money(123_000, "VND"),
            note=SECRET_NOTE,
            spent_on=date(2026, 12, 16),
        ),
    )
    task = schedule.create_task(db_session, victim.id, TaskDraft(title=SECRET_TASK))
    event = events.create_event(
        db_session,
        victim,
        EventDraft(
            title=SECRET_EVENT,
            first_day=date(2026, 12, 16),
            last_day=date(2026, 12, 16),
            recurrence=Recurrence(frequency="daily"),
        ),
    )
    group_id = groups.create_group(db_session, victim.id, SECRET_GROUP).id
    picture = BytesIO()
    Image.new("RGB", (8, 8)).save(picture, "PNG")
    message_id = groups.send_message(
        db_session, victim.id, group_id, SECRET_MESSAGE, picture.getvalue()
    ).id
    groups.add_emoji(db_session, victim.id, "meo", picture.getvalue())
    group_message = groups.list_changes(db_session, victim.id, group_id, 0).new_messages[1]
    group_expense = group_expenses.record_expense(
        db_session,
        victim,
        group_id,
        group_expenses.SharedExpenseDraft(
            Money(50_000, "VND"), SECRET_NOTE, victim.id, frozenset({victim.id})
        ),
    )
    message = feedback.send_feedback(
        db_session, victim.id, FeedbackDraft(kind="idea", content=SECRET_FEEDBACK)
    )
    friend = make_user("friend-of-victim@example.com")
    friends.send_friend_request(db_session, friend.id, victim.id)
    return {
        "user": victim,
        "category": category,
        "expense": expense,
        "task": task,
        "event": event,
        "group_id": group_id,
        "message_id": message_id,
        "image_id": group_message.image.id,
        "emoji_id": groups.list_emoji(db_session)[-1].id,
        "group_expense_id": group_expense.id,
        "feedback": message,
    }


@pytest.fixture
def attacker_client(client, make_user, password, log_in):
    attacker = make_user("attacker@example.com")
    log_in(client, attacker.email, password)
    client.user = attacker
    return client


def test_every_id_route_is_covered():
    routes = id_routes()
    assert routes, "Không tìm thấy route nào có id: kiểm tra lại cách liệt kê route"
    for method, path in routes:
        for parameter in ID_PARAMETER.findall(path):
            assert parameter in ID_PROVIDERS, (
                f"{method} {path}: thêm cách lấy '{parameter}' vào ID_PROVIDERS"
            )


@pytest.mark.parametrize(("method", "path"), id_routes())
def test_other_users_records_return_404(method, path, attacker_client, victim_data, db_session):
    url = ID_PARAMETER.sub(lambda match: str(ID_PROVIDERS[match[1]](victim_data)), path)
    url = url.replace("{operation}", "delete")  # thao tác nặng nhất của trang quản trị
    url = url.replace("{original_date}", "2026-12-16")
    attacker_category = expenses.list_categories(db_session, attacker_client.user.id)[0]
    # Form hợp lệ, để nếu có 404 thì đó là vì quyền sở hữu, không phải vì dữ liệu sai
    form = {
        "name": "bi-doi-ten",
        "amount": "1.000",
        "category_id": str(attacker_category.id),
        "note": "bi-sua",
        "spent_on": "01/12/2026",
        "user_id": str(victim_data["user"].id),
        "title": "bi-doi-ten",
        "status": "cancelled",
        "is_handled": "true",
        "planned_for": "2026-12-01" if path.endswith("/plan") else "01/12/2026",
        "email": attacker_client.user.email,
        "message": "bi-chen-vao",
        "after": "0",
        "emoji": "thích",
        "description": "bi-chen-vao",
        "payer": str(attacker_client.user.id),
        "participants": str(attacker_client.user.id),
        "first_day": "01/12/2026",
        "is_all_day": "true",
        "duration": "hour",
    }
    response = attacker_client.request(
        method,
        url,
        data=form if method == "POST" else None,
        params={"after": 0, "before": 1_000_000} if "/groups/" in path else None,
        follow_redirects=False,
    )
    assert response.status_code == 404, f"{method} {url} trả {response.status_code}"

    victim_id = victim_data["user"].id
    db_session.expire_all()
    expense = expenses.get_expense(db_session, victim_id, victim_data["expense"].id)
    assert (expense.amount_minor, expense.note) == (123_000, SECRET_NOTE)
    category = expenses.get_category(db_session, victim_id, victim_data["category"].id)
    assert (category.name, category.is_archived) == (SECRET_CATEGORY, False)
    task = schedule.get_task(db_session, victim_id, victim_data["task"].id)
    assert (task.title, task.status, task.planned_for) == (SECRET_TASK, "todo", None)
    event = events.get_event(db_session, victim_id, victim_data["event"].id)
    assert (event.title, event.start_date) == (SECRET_EVENT, date(2026, 12, 16))
    occurrence = events.get_occurrence(
        db_session, victim_data["user"], event.id, date(2026, 12, 16)
    )
    assert occurrence.title == SECRET_EVENT
    group_id = victim_data["group_id"]
    assert [member.user_id for member in groups.list_members(db_session, victim_id, group_id)] == [
        victim_id
    ]
    changes = groups.list_changes(db_session, victim_id, group_id, 0)
    [group_message] = [message for message in changes.new_messages if not message.is_activity]
    assert (group_message.body, group_message.reactions) == (SECRET_MESSAGE, [])
    assert groups.list_emoji(db_session)[-1].name == "meo"
    shared_expenses = group_expenses.list_expenses(db_session, victim_id, group_id).expenses
    assert [expense.description for expense in shared_expenses] == [SECRET_NOTE]
    assert len(friends.list_friendships(db_session, victim_id).received) == 1
    assert feedback.list_sent_feedback(db_session, victim_id)[0].handled_at is None


@pytest.mark.parametrize(
    "path",
    [
        "/expenses",
        "/expenses?month=2026-12",
        "/expenses?q=a",
        "/expenses/day/2026-12-16",
        "/expenses/categories",
        "/schedule/tasks",
        "/schedule/calendar?day=2026-12-16",
        "/schedule/partials/daily-events?date=2026-12-16",
        "/groups",
        "/groups/friends",
        "/groups/partials/presence",
        "/feedback",
    ],
)
def test_list_pages_do_not_show_other_users_data(path, attacker_client, victim_data):
    page = attacker_client.get(path)
    assert page.status_code == 200
    assert SECRET_NOTE not in page.text
    assert SECRET_CATEGORY not in page.text
    assert "123.000" not in page.text
    assert SECRET_TASK not in page.text
    assert SECRET_EVENT not in page.text
    assert SECRET_GROUP not in page.text
    assert SECRET_FEEDBACK not in page.text
    assert "friend-of-victim" not in page.text


def test_cannot_record_expense_into_other_users_category(attacker_client, victim_data, db_session):
    response = attacker_client.post(
        "/expenses",
        data={"line": "1.000", "category_id": str(victim_data["category"].id)},
        follow_redirects=False,
    )
    assert response.status_code == 400
    assert expenses.list_recent_expenses(db_session, attacker_client.user.id) == []
