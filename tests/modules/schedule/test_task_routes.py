import re
from datetime import timedelta

import pytest

from stoa_keep.core.users import logical_today_for
from stoa_keep.core.vietnamese_dates import format_date
from stoa_keep.modules.schedule import service


@pytest.fixture
def today(logged_in_client):
    return logical_today_for(logged_in_client.user)


@pytest.fixture
def board(logged_in_client, db_session):
    def _board():
        db_session.expire_all()
        return service.task_board(db_session, logged_in_client.user)

    return _board


def add_task(client, title="Gọi cho mẹ", **fields):
    return client.post("/schedule/tasks", data={"title": title, **fields}, follow_redirects=False)


def test_tasks_require_login(client):
    assert client.get("/schedule/tasks", follow_redirects=False).status_code == 303


def test_empty_page_says_what_each_place_is_for(logged_in_client):
    page = logged_in_client.get("/schedule/tasks").text
    assert "Treo việc đầu tiên" in page
    assert page.count('class="empty-state"') == 2
    assert "Đèn hôm trước chưa thắp" not in page
    assert "Việc đã bỏ" not in page


def test_add_task_for_today(logged_in_client, today, board):
    response = add_task(logged_in_client, planned_for=format_date(today), due_on="31/12/2099")
    assert response.status_code == 303
    assert board().today[0].planned_for == today
    page = logged_in_client.get("/schedule/tasks").text
    assert "Gọi cho mẹ" in page
    assert "Hạn 31/12/2099" in page
    assert "<strong>0/1</strong> đèn đã thắp" in page


def test_invalid_form_keeps_what_was_typed_and_explains_each_field(logged_in_client, board):
    response = add_task(logged_in_client, title=" ", note="giữ lại", due_on="31/02/2026")
    assert response.status_code == 400
    assert 'id="title-message">Bạn chưa viết việc cần làm.</p>' in response.text
    assert 'id="due_on-message">Ngày chưa đúng.' in response.text
    assert 'value="giữ lại"' in response.text
    assert board().later == []


def test_edit_opens_in_the_row_and_saves(logged_in_client, board):
    add_task(logged_in_client)
    task = board().later[0]
    page = logged_in_client.get(f"/schedule/tasks?edit={task.id}").text
    row = re.search(rf'<li id="task-{task.id}".*?</li>', page, flags=re.DOTALL)[0]
    assert 'value="Gọi cho mẹ"' in row

    url = f"/schedule/tasks/{task.id}/edit"
    wrong = logged_in_client.post(url, data={"title": ""})
    assert wrong.status_code == 400
    assert 'id="edit-title-message">Bạn chưa viết việc cần làm.</p>' in wrong.text
    assert 'id="title-message" hidden' in wrong.text

    logged_in_client.post(url, data={"title": "Gọi cho bố", "planned_for": "1/1/2099"})
    changed = board().later[0]
    assert (changed.title, changed.planned_for.year) == ("Gọi cho bố", 2099)


def test_todays_task_is_a_lamp_that_lights_when_done(logged_in_client, today, board):
    add_task(logged_in_client, "một", planned_for=format_date(today))
    add_task(logged_in_client, "hai", planned_for=format_date(today))
    first = board().today[0]
    assert "is-lit" not in logged_in_client.get("/schedule/tasks").text
    logged_in_client.post(f"/schedule/tasks/{first.id}/status", data={"status": "done"})
    page = logged_in_client.get("/schedule/tasks").text
    lamps = re.findall(r'<li class="bay( is-lit)?" id="lamp-(\d+)"', page)
    assert lamps[0] == (" is-lit", str(first.id)), "Đèn vừa thắp phải ở nguyên chỗ cũ"
    assert lamps[1][0] == ""


@pytest.mark.parametrize(("task_count", "bay_count"), [(0, 4), (1, 4), (5, 5), (7, 8), (9, 12)])
def test_porch_always_has_full_floors(logged_in_client, today, task_count, bay_count):
    for number in range(task_count):
        add_task(logged_in_client, f"việc {number}", planned_for=format_date(today))
    page = logged_in_client.get("/schedule/tasks").text
    assert len(re.findall(r'<li class="bay\b', page)) == bay_count


def test_editing_a_lamp_opens_the_form_right_below_the_porch(logged_in_client, today, board):
    add_task(logged_in_client, planned_for=format_date(today))
    page = logged_in_client.get(f"/schedule/tasks?edit={board().today[0].id}").text
    assert "Sửa việc hôm nay" in page
    assert page.count('id="edit-title"') == 1
    assert "Treo một việc mới" not in page


def test_leftover_task_can_move_to_today_or_be_dropped(logged_in_client, today, board):
    yesterday = format_date(today - timedelta(days=1))
    add_task(logged_in_client, "một", planned_for=yesterday)
    add_task(logged_in_client, "hai", planned_for=yesterday)
    page = logged_in_client.get("/schedule/tasks").text
    assert "Đèn hôm trước chưa thắp" in page
    assert "Đổi ngày" in page

    first, second = board().leftover
    logged_in_client.post(f"/schedule/tasks/{first.id}/plan", data={"planned_for": str(today)})
    logged_in_client.post(f"/schedule/tasks/{second.id}/status", data={"status": "cancelled"})
    after = board()
    assert [task.title for task in after.today] == ["một"]
    assert [task.title for task in after.cancelled] == ["hai"]
    assert after.leftover == []


def test_cancelled_task_is_deleted_only_from_its_own_form(logged_in_client, board):
    add_task(logged_in_client)
    task_id = board().later[0].id
    assert f"/schedule/tasks/{task_id}/delete" not in logged_in_client.get("/schedule/tasks").text
    logged_in_client.post(f"/schedule/tasks/{task_id}/status", data={"status": "cancelled"})
    page = logged_in_client.get("/schedule/tasks").text
    assert f"/schedule/tasks/{task_id}/delete" in page
    assert "Xóa rồi không lấy lại được." in page
    logged_in_client.post(f"/schedule/tasks/{task_id}/delete")
    assert board().cancelled == []


def test_unknown_task_cannot_be_opened_for_editing(logged_in_client):
    assert logged_in_client.get("/schedule/tasks?edit=999999").status_code == 404


def test_home_card_counts_today(logged_in_client, today, board):
    add_task(logged_in_client, planned_for=format_date(today))
    logged_in_client.post(f"/schedule/tasks/{board().today[0].id}/status", data={"status": "done"})
    assert "1/1 xong" in logged_in_client.get("/").text


def test_lighting_the_last_lamp_gets_its_own_message(logged_in_client, today, board):
    add_task(logged_in_client, "một", planned_for=format_date(today))
    add_task(logged_in_client, "hai", planned_for=format_date(today))
    page = logged_in_client.get("/schedule/tasks").text
    assert "Đã thắp: một. Còn 1 ngọn nữa." in page
    first = board().today[0]
    logged_in_client.post(f"/schedule/tasks/{first.id}/status", data={"status": "done"})
    page = logged_in_client.get("/schedule/tasks").text
    assert "Đã tắt đèn: một" in page
    assert 'data-saved-message="Cả hiên đã sáng. Hôm nay bạn làm trọn rồi."' in page
