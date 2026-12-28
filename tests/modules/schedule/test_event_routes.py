import re
from datetime import date, timedelta

import pytest

from stoa_keep.core.users import logical_today_for
from stoa_keep.core.vietnamese_dates import format_date
from stoa_keep.modules.schedule import event_service

CHRISTMAS = "/schedule/calendar?day=2026-12-25"


@pytest.fixture
def events_on(logged_in_client, db_session):
    def _events_on(day):
        db_session.expire_all()
        user = logged_in_client.user
        return event_service.list_calendar_days(db_session, user, day, 1)[0].occurrences

    return _events_on


def add_event(client, title="Khám răng", first_day="25/12/2026", start_time="8h30", **fields):
    form = {"title": title, "first_day": first_day, "start_time": start_time, **fields}
    return client.post("/schedule/events", data=form, follow_redirects=False)


def test_calendar_requires_login(client):
    assert client.get("/schedule/calendar", follow_redirects=False).status_code == 303


def test_empty_calendar_opens_on_today(logged_in_client):
    page = logged_in_client.get("/schedule/calendar").text
    today = logical_today_for(logged_in_client.user)
    assert f"Hôm nay, {format_date(today)}" in page
    assert "Ngày này còn trống." in page
    assert len(re.findall(r'<li class="bay\b', page)) == 7
    assert "Về hôm nay" not in page


def test_week_runs_from_monday_to_sunday(logged_in_client):
    page = logged_in_client.get(CHRISTMAS).text
    assert "<h1>21/12 - 27/12/2026</h1>" in page
    assert "/schedule/calendar?day=2026-12-18" in page
    assert "/schedule/calendar?day=2027-01-01" in page
    assert re.search(r'id="day-2026-12-25" aria-current="date"', page)


def test_added_event_opens_its_day_and_lasts_an_hour_by_default(logged_in_client):
    response = add_event(logged_in_client)
    assert response.headers["location"] == CHRISTMAS
    page = logged_in_client.get(CHRISTMAS).text
    assert page.count("08:30 - 09:30") == 2, "Hiện cả ở tuần lẫn ở chi tiết của ngày"


def test_default_hour_can_cross_midnight(logged_in_client, events_on):
    add_event(logged_in_client, start_time="23:30")
    assert events_on(date(2026, 12, 26))[0].time_label(date(2026, 12, 26)) == "Đến 00:30"


def test_all_day_event_ignores_times_left_in_the_form(logged_in_client, events_on):
    add_event(logged_in_client, is_all_day="true", last_day="26/12/2026", end_time="sai")
    assert events_on(date(2026, 12, 26))[0].starts_at is None


@pytest.mark.parametrize(
    ("fields", "name", "message"),
    [
        ({"title": " "}, "title", "Bạn chưa viết tên sự kiện."),
        ({"first_day": "31/02/2026"}, "first_day", "Ngày chưa đúng."),
        ({"first_day": "25/12/0202"}, "first_day", "Lịch chỉ nhận ngày từ năm 2000"),
        ({"last_day": "24/12/2026", "end_time": "9"}, "last_day", "Ngày kết thúc phải từ"),
        ({"start_time": ""}, "start_time", "Bạn chưa nhập giờ"),
        ({"start_time": "25:00"}, "start_time", "Giờ chưa đúng."),
        ({"end_time": "8:30"}, "end_time", "Phải sau giờ bắt đầu."),
        ({"last_day": "26/12/2026"}, "end_time", "Sự kiện nhiều ngày cần giờ kết thúc."),
    ],
)
def test_invalid_field_is_explained_below_it(logged_in_client, events_on, fields, name, message):
    response = add_event(logged_in_client, **{"title": "Giữ lại chữ này"} | fields)
    assert response.status_code == 400
    assert f'id="{name}-message">{message}' in response.text
    assert response.headers["HX-Push-Url"] == "false"
    if name != "title":
        assert 'value="Giữ lại chữ này"' in response.text
    assert events_on(date(2026, 12, 25)) == []


def test_edit_form_shows_the_event_and_saves(logged_in_client, events_on):
    add_event(logged_in_client, end_time="7", last_day="26/12/2026")
    event_id = events_on(date(2026, 12, 25))[0].event_id
    page = logged_in_client.get(f"/schedule/calendar?edit={event_id}").text
    for value in ("Khám răng", "25/12/2026", "26/12/2026", "08:30", "07:00"):
        assert f'value="{value}"' in page

    url = f"/schedule/events/{event_id}/edit"
    wrong = logged_in_client.post(url, data={"title": ""})
    assert wrong.status_code == 400
    assert f'action="{url}"' in wrong.text

    form = {"title": "Tái khám", "first_day": "28/12/2026", "start_time": "9", "end_time": "10"}
    saved = logged_in_client.post(url, data=form, follow_redirects=False)
    assert saved.headers["location"] == "/schedule/calendar?day=2026-12-28"
    assert events_on(date(2026, 12, 25)) == []
    assert events_on(date(2026, 12, 28))[0].title == "Tái khám"


def test_event_ending_at_midnight_can_be_saved_again_unchanged(logged_in_client, events_on):
    add_event(logged_in_client, start_time="20", end_time="0:00", last_day="26/12/2026")
    before = events_on(date(2026, 12, 25))[0]
    page = logged_in_client.get(f"/schedule/calendar?edit={before.event_id}").text
    names = ("title", "first_day", "last_day", "start_time", "end_time")
    form = {name: re.search(rf'name="{name}" value="([^"]*)"', page)[1] for name in names}
    logged_in_client.post(f"/schedule/events/{before.event_id}/edit", data=form)
    assert events_on(date(2026, 12, 25)) == [before]


def test_delete_is_offered_only_while_editing(logged_in_client, events_on):
    add_event(logged_in_client)
    event_id = events_on(date(2026, 12, 25))[0].event_id
    url = f"/schedule/events/{event_id}/delete"
    assert url not in logged_in_client.get(CHRISTMAS).text
    page = logged_in_client.get(f"{CHRISTMAS}&edit={event_id}").text
    assert url in page
    assert "Xóa rồi không lấy lại được." in page
    assert logged_in_client.post(url, follow_redirects=False).headers["location"] == CHRISTMAS
    assert events_on(date(2026, 12, 25)) == []


@pytest.mark.parametrize("query", ["edit=999999", "day=1999-12-31", "day=9999-12-31"])
def test_calendar_outside_what_exists_is_not_found(logged_in_client, query):
    assert logged_in_client.get(f"/schedule/calendar?{query}").status_code == 404


def test_series_is_created_and_edited_through_the_page(logged_in_client, events_on):
    add_event(logged_in_client, repeat="weekly", weekdays=["4", "6"], repeat_until="31/01/2027")
    page = logged_in_client.get(CHRISTMAS).text
    assert "Lặp hằng tuần: T6, CN, tới 31/01/2027" in page
    first = events_on(date(2026, 12, 25))[0]
    assert f"edit={first.event_id}&amp;on=2026-12-25" in page

    page = logged_in_client.get(f"/schedule/calendar?edit={first.event_id}").text
    assert "Sửa cả chuỗi" in page
    assert 'name="repeat" value="weekly" checked' in page
    assert re.findall(r'name="weekdays" value="(\d)" checked', page) == ["4", "6"]
    assert 'value="31/01/2027"' in page
    assert "Xóa cả chuỗi" in page


def test_one_occurrence_is_changed_then_cancelled_through_the_page(logged_in_client, events_on):
    add_event(logged_in_client, repeat="weekly")
    event_id = events_on(date(2026, 12, 25))[0].event_id
    page = logged_in_client.get(f"/schedule/calendar?edit={event_id}&on=2027-01-01").text
    url = f"/schedule/events/{event_id}/occurrences/2027-01-01"
    assert f'action="{url}/edit"' in page
    assert f'action="{url}/cancel"' in page
    assert 'name="repeat"' not in page
    assert 'name="first_day" value="01/01/2027"' in page

    wrong = logged_in_client.post(f"{url}/edit", data={"title": ""})
    assert wrong.status_code == 400
    assert f'action="{url}/edit"' in wrong.text

    form = {"title": "Khám bù", "first_day": "02/01/2027", "start_time": "10", "repeat": "daily"}
    saved = logged_in_client.post(f"{url}/edit", data=form, follow_redirects=False)
    assert saved.headers["location"] == "/schedule/calendar?day=2027-01-02"
    assert [item.title for item in events_on(date(2027, 1, 2))] == ["Khám bù"]
    assert events_on(date(2027, 1, 3)) == []

    logged_in_client.post(f"{url}/cancel")
    assert events_on(date(2027, 1, 2)) == []
    assert [item.title for item in events_on(date(2027, 1, 8))] == ["Khám răng"]


@pytest.mark.parametrize(
    ("fields", "name", "message"),
    [
        ({"repeat_until": "24/12/2026"}, "repeat_until", "Chưa tới lần nào"),
        ({"repeat_until": "sai"}, "repeat_until", "Ngày chưa đúng."),
        ({"last_day": "25/12/2027", "end_time": "9"}, "last_day", "Sự kiện lặp lại kéo dài tối đa"),
    ],
)
def test_invalid_repeat_is_explained(logged_in_client, events_on, fields, name, message):
    response = add_event(logged_in_client, repeat="daily", **fields)
    assert response.status_code == 400
    assert f'id="{name}-message">{message}' in response.text
    assert events_on(date(2026, 12, 25)) == []


def test_day_without_an_occurrence_cannot_be_edited(logged_in_client, events_on):
    add_event(logged_in_client, repeat="weekly")
    event_id = events_on(date(2026, 12, 25))[0].event_id
    url = f"/schedule/calendar?edit={event_id}&on=2026-12-26"
    assert logged_in_client.get(url).status_code == 404


def test_daily_review_shows_the_events_of_that_day(logged_in_client):
    today = logical_today_for(logged_in_client.user)
    yesterday = today - timedelta(days=1)
    path = "/schedule/partials/daily-events?date="
    assert "Hôm nay không có sự kiện nào." in logged_in_client.get(f"{path}{today}").text
    assert "Ngày này không có sự kiện nào." in logged_in_client.get(f"{path}{yesterday}").text

    add_event(logged_in_client, "Tập gym", format_date(yesterday), "6h", repeat="daily")
    for day in (yesterday, today):
        section = logged_in_client.get(f"{path}{day}").text
        assert "06:00 - 07:00" in section
        assert "Tập gym" in section
        assert f"/schedule/calendar?day={day}" in section


def test_calendar_shows_day_and_month_separately_so_phones_can_hide_the_month(logged_in_client):
    page = logged_in_client.get("/schedule/calendar?day=2026-12-28").text
    assert '28<span class="day-month">/12</span>' in page
    assert '03<span class="day-month">/01</span>' in page
