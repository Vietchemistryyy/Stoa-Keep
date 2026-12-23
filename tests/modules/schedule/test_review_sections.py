from datetime import timedelta

import pytest

from stoa_keep.core.users import logical_today_for
from stoa_keep.modules.schedule import service
from stoa_keep.modules.schedule.schemas import TaskDraft


@pytest.fixture
def user(logged_in_client):
    return logged_in_client.user


@pytest.fixture
def today(user):
    return logical_today_for(user)


@pytest.fixture
def add_task(db_session, user):
    def _add_task(title, planned_for=None, status="todo"):
        task = service.create_task(
            db_session, user.id, TaskDraft(title=title, planned_for=planned_for)
        )
        return service.set_task_status(db_session, user.id, task.id, status)

    return _add_task


def test_day_tasks_leave_out_cancelled_ones(db_session, user, today, add_task):
    add_task("chưa xong", today)
    add_task("xong", today, "done")
    add_task("đã bỏ", today, "cancelled")
    add_task("làm sớm", today + timedelta(days=3), "done")
    tasks = service.day_tasks(db_session, user, today)
    assert [task.title for task in tasks.open] == ["chưa xong"]
    assert [task.title for task in tasks.done] == ["xong", "làm sớm"]


def test_task_finished_late_is_shown_as_done_on_the_day_it_was_planned(
    db_session, user, today, add_task
):
    yesterday = today - timedelta(days=1)
    add_task("trễ một hôm", yesterday, "done")
    assert [task.title for task in service.day_tasks(db_session, user, yesterday).done] == [
        "trễ một hôm"
    ]


def test_candidates_skip_tasks_already_given_a_later_day(db_session, user, today, add_task):
    add_task("chưa xếp ngày")
    add_task("tuần sau", today + timedelta(days=7))
    add_task("còn dở", today - timedelta(days=1))
    add_task("hôm nay", today)
    add_task("ngày mai", today + timedelta(days=1))
    candidates = service.tomorrow_candidates(service.task_board(db_session, user))
    assert [task.title for task in candidates] == ["hôm nay", "còn dở", "chưa xếp ngày"]


def test_only_today_can_be_ticked(logged_in_client, today, add_task):
    yesterday = today - timedelta(days=1)
    add_task("việc", today)
    add_task("việc cũ", yesterday)
    path = "/schedule/partials/daily-summary?date="
    assert "Xong <strong>0/1</strong> việc" in logged_in_client.get(f"{path}{today}").text
    assert "<form" in logged_in_client.get(f"{path}{today}").text
    assert "<form" not in logged_in_client.get(f"{path}{yesterday}").text


def test_add_a_task_for_tomorrow(logged_in_client, db_session, user, today):
    path = "/schedule/partials/plan-tomorrow"
    blank = logged_in_client.post(path, data={"title": " "})
    assert blank.status_code == 400
    assert "Bạn chưa viết việc cần làm." in blank.text

    added = logged_in_client.post(path, data={"title": "Dậy sớm"})
    assert added.status_code == 200
    assert "Dậy sớm" in added.text
    assert service.task_board(db_session, user).tomorrow[0].planned_for == today + timedelta(days=1)
