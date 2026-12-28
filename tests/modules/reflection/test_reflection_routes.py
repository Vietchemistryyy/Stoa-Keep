from datetime import date, timedelta
from html import escape

import pytest

from stoa_keep.core.users import logical_today_for
from stoa_keep.modules.reflection import service
from stoa_keep.modules.reflection.moods import MOODS
from stoa_keep.modules.reflection.schemas import EntryContent


@pytest.fixture
def today(logged_in_client):
    return logical_today_for(logged_in_client.user)


def autosave(client, day, **form):
    return client.put(f"/reflection/partials/editor?date={day}", data=form)


def test_reflection_requires_login(client):
    assert client.get("/reflection", follow_redirects=False).status_code == 303


def test_saving_without_javascript_shows_the_text_again(logged_in_client, today):
    response = logged_in_client.post(
        f"/reflection/{today}",
        data={"did_well": "Gọi cho mẹ\r\nĐi bộ", "mood": "4", "version": "0"},
        follow_redirects=False,
    )
    assert response.status_code == 303
    page = logged_in_client.get(response.headers["location"]).text
    assert "Gọi cho mẹ\nĐi bộ</textarea>" in page
    assert 'name="mood" value="4" checked' in page
    assert 'name="version" value="1"' in page


def test_autosave_answers_only_with_status(logged_in_client, today):
    response = autosave(logged_in_client, today, did_well="Đọc sách", mood="", version="0")
    assert response.status_code == 200
    assert "Đã lưu" in response.text
    assert 'name="version" value="1"' in response.text
    assert "reflection-week" not in response.text
    assert "<textarea" not in response.text
    assert "<html" not in response.text


def test_autosave_also_updates_the_week_on_the_reflection_page(logged_in_client, today):
    autosave_url = f"/reflection/partials/editor?date={today}&shows_week=true"
    assert escape(autosave_url) in logged_in_client.get("/reflection").text
    response = logged_in_client.put(autosave_url, data={"mood": "5"})
    assert 'id="reflection-week" hx-swap-oob="true"' in response.text


def test_written_night_is_lit_in_the_color_of_its_mood(logged_in_client, today):
    night = f'id="night-{today}"'
    assert f'<li class="bay" {night}>' in logged_in_client.get("/reflection").text
    autosave(logged_in_client, today, did_well="Đi bộ")
    assert f'<li class="bay is-lit" {night}>' in logged_in_client.get("/reflection").text
    autosave(logged_in_client, today, did_well="Đi bộ", mood="5", version="1")
    page = logged_in_client.get("/reflection").text
    assert f'<li class="bay is-lit" {night} style="--flame: {MOODS[5].color}">' in page


def test_conflict_shows_the_other_version_and_overwrites_only_when_asked(logged_in_client, today):
    autosave(logged_in_client, today, did_well="bản điện thoại", version="0")
    conflict = autosave(logged_in_client, today, did_well="bản laptop", version="0")
    assert conflict.status_code == 409
    assert "bản điện thoại" in conflict.text
    assert 'name="version" value="0"' in conflict.text
    assert 'name="replaces_version" value="1"' in conflict.text

    chosen = autosave(
        logged_in_client, today, did_well="bản laptop", version="0", replaces_version="1"
    )
    assert chosen.status_code == 200
    assert "bản laptop</textarea>" in logged_in_client.get("/reflection").text


def test_conflict_without_javascript_keeps_what_was_typed(logged_in_client, today):
    autosave(logged_in_client, today, did_well="bản kia", version="0")
    page = logged_in_client.post(f"/reflection/{today}", data={"did_well": "bản này"})
    assert page.status_code == 409
    assert "bản này</textarea>" in page.text
    assert "<dd>bản kia</dd>" in page.text


def test_text_is_escaped(logged_in_client, today):
    autosave(logged_in_client, today, free_text="</textarea><script>x</script>", version="0")
    assert "<script>x" not in logged_in_client.get("/reflection").text


def test_tomorrow_is_not_available(logged_in_client, today):
    tomorrow = today + timedelta(days=1)
    assert logged_in_client.get(f"/reflection/{tomorrow}").status_code == 404
    assert autosave(logged_in_client, tomorrow, did_well="x").status_code == 404
    assert f'href="/reflection/{tomorrow}"' not in logged_in_client.get("/reflection").text


@pytest.mark.parametrize("bad", [{"mood": "6"}, {"free_text": "a" * 10_001}])
def test_invalid_content_is_not_saved(logged_in_client, today, db_session, bad):
    assert autosave(logged_in_client, today, **bad).status_code == 422
    assert service.get_entry(db_session, logged_in_client.user.id, today) is None


def test_other_users_entry_is_never_shown_or_changed(
    logged_in_client, today, db_session, make_user
):
    other = make_user("other@example.com")
    service.save_entry(db_session, other, today, EntryContent(did_well="bí mật"), 0)
    for path in ("/reflection", f"/reflection/{today}", "/"):
        assert "bí mật" not in logged_in_client.get(path).text
    assert "bí mật" not in autosave(logged_in_client, today, did_well="mới", version="1").text
    db_session.expire_all()
    assert service.get_entry(db_session, other.id, today).did_well == "bí mật"


def test_home_card_tells_whether_today_is_written(logged_in_client, today):
    assert "Chưa viết" in logged_in_client.get("/").text
    autosave(logged_in_client, today, mood="3")
    page = logged_in_client.get("/").text
    assert "Đã viết" in page
    assert "1 bài" in page


def test_calendar_lights_written_nights_and_links_to_them(logged_in_client, today):
    autosave(logged_in_client, today, mood="5")
    page = logged_in_client.get("/reflection/calendar").text
    assert f'<li class="bay is-lit" id="night-{today}" style="--flame: {MOODS[5].color}">' in page
    assert f'href="/reflection/{today}" aria-current="date"' in page
    assert "<strong>1</strong> đêm đã viết" in page
    assert "Tháng sau" not in page


def test_calendar_shows_the_month_of_the_given_day(logged_in_client):
    page = logged_in_client.get("/reflection/calendar?date=2024-02-10").text
    assert "Tháng 02/2024" in page
    assert 'id="night-2024-02-29"' in page
    assert 'href="/reflection/calendar?date=2024-01-31" aria-label="Tháng trước"' in page
    assert 'aria-label="Tháng sau"' in page


@pytest.mark.parametrize("day", ["1999-12-31", "9999-12-31"])
def test_calendar_of_a_month_that_cannot_have_entries_is_not_found(logged_in_client, day):
    assert logged_in_client.get(f"/reflection/calendar?date={day}").status_code == 404


def test_entry_page_shows_what_was_written_on_this_day_in_past_years(
    logged_in_client, db_session, make_user
):
    other = make_user("other@example.com")
    past_day = date(2024, 12, 16)
    service.save_entry(db_session, other, past_day, EntryContent(did_well="bí mật"), 0)
    assert "Ngày này năm trước" not in logged_in_client.get("/reflection/2025-12-16").text
    service.save_entry(
        db_session, logged_in_client.user, past_day, EntryContent(did_well="<b>Đọc</b>", mood=4), 0
    )
    page = logged_in_client.get("/reflection/2025-12-16").text
    assert "Ngày này năm trước" in page
    assert "1 năm trước, dễ chịu" in page
    assert "<dd>&lt;b&gt;Đọc&lt;/b&gt;</dd>" in page
    assert "bí mật" not in page


def test_browser_does_not_bring_back_an_older_text(logged_in_client):
    """Trình duyệt tự điền lại chữ cũ vào trang mang số bản mới thì lần lưu sau sẽ ghi đè bài của
    thiết bị khác mà không báo."""
    page = logged_in_client.get("/reflection")
    assert page.headers["Cache-Control"] == "no-store"
    assert 'aria-label="Suy ngẫm" autocomplete="off"' in page.text


def test_week_shows_day_and_month_separately_so_phones_can_hide_the_month(logged_in_client):
    page = logged_in_client.get("/reflection/2025-12-29").text
    assert '29<span class="day-month">/12</span>' in page
    assert '04<span class="day-month">/01</span>' in page
