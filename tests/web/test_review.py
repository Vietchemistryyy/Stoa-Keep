import re
from datetime import timedelta

import pytest

from stoa_keep.core import daily_review
from stoa_keep.core.daily_review import DailyReviewSection
from stoa_keep.core.money import Money
from stoa_keep.core.users import logical_today_for
from stoa_keep.modules.expenses import service as expenses
from stoa_keep.modules.reflection import service as reflection
from stoa_keep.modules.reflection.schemas import EntryContent
from stoa_keep.modules.schedule import service as schedule
from stoa_keep.modules.schedule.schemas import TaskDraft


@pytest.fixture
def today(logged_in_client):
    return logical_today_for(logged_in_client.user)


def section_paths(page: str) -> list[str]:
    return re.findall(r'class="review-content" hx-get="([^"]+)"', page)


def test_review_requires_login(client):
    assert client.get("/review", follow_redirects=False).status_code == 303


def test_today_has_every_section_in_order_and_each_one_loads(logged_in_client, today):
    paths = section_paths(logged_in_client.get("/review").text)
    assert paths == [
        f"/schedule/partials/daily-summary?date={today}",  # nằm trong cảnh đầu trang
        f"/expenses/partials/daily-summary?date={today}",
        f"/schedule/partials/daily-events?date={today}",
        f"/schedule/partials/plan-tomorrow?date={today}",
        f"/reflection/partials/editor?date={today}",
    ]
    for path in paths:
        section = logged_in_client.get(path)
        assert section.status_code == 200
        assert "<html" not in section.text


def test_past_day_does_not_offer_to_plan_tomorrow(logged_in_client, today):
    page = logged_in_client.get(f"/review/{today - timedelta(days=1)}").text
    assert len(section_paths(page)) == 4
    assert f'href="/review/{today}"' in page


@pytest.mark.parametrize(
    "path",
    [
        "/review/{day}",
        "/expenses/partials/daily-summary?date={day}",
        "/schedule/partials/daily-summary?date={day}",
        "/schedule/partials/daily-events?date={day}",
        "/reflection/partials/editor?date={day}",
    ],
)
def test_day_that_has_not_come_is_not_found(logged_in_client, today, path):
    for day in (today + timedelta(days=1), "9999-12-31", "0001-01-01"):
        assert logged_in_client.get(path.format(day=day)).status_code == 404


def test_each_script_is_loaded_once(logged_in_client):
    page = logged_in_client.get("/review").text
    assert page.count("/static/tasks.js") == 1
    assert page.count("/static/lamps.js") == 1
    assert page.count("/static/reflection-draft.js") == 1


def test_new_section_appears_without_changing_the_page(logged_in_client, monkeypatch):
    monkeypatch.setattr(daily_review, "_sections", dict(daily_review._sections))
    daily_review.register_section(
        DailyReviewSection(key="sleep", title="Giấc ngủ", order=5, partial_path="/sleep")
    )
    page = logged_in_client.get("/review").text
    assert "Giấc ngủ" in page
    assert section_paths(page)[1].startswith("/sleep?date=")


def test_sections_never_show_other_users_data(logged_in_client, today, db_session, make_user):
    other = make_user("other@example.com")
    category = expenses.list_categories(db_session, other.id)[0]
    expenses.create_expense(
        db_session,
        other,
        expenses.ExpenseDraft(category_id=category.id, amount=Money(1000, "VND"), note="bí mật"),
    )
    reflection.save_entry(db_session, other, today, EntryContent(did_well="bí mật"), 0)
    for day in (None, today, today + timedelta(days=1)):
        schedule.create_task(db_session, other.id, TaskDraft(title="bí mật", planned_for=day))
    for path in section_paths(logged_in_client.get("/review").text):
        assert "bí mật" not in logged_in_client.get(path).text
