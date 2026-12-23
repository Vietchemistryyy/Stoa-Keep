from datetime import timedelta

from stoa_keep.core.money import Money
from stoa_keep.core.users import logical_today_for
from stoa_keep.modules.expenses import service


def test_daily_summary_shows_only_that_day(logged_in_client, db_session):
    user = logged_in_client.user
    today = logical_today_for(user)
    category = service.list_categories(db_session, user.id)[0]
    for note, amount, day in [("Phở", 45_000, today), ("Bún", 30_000, today - timedelta(days=1))]:
        draft = service.ExpenseDraft(
            category_id=category.id, amount=Money(amount, "VND"), note=note, spent_on=day
        )
        service.create_expense(db_session, user, draft)
    section = logged_in_client.get(f"/expenses/partials/daily-summary?date={today}").text
    assert "Phở" in section
    assert "<strong>45.000 ₫</strong>" in section
    assert "Bún" not in section
    assert section.count("flex-grow: ") == 1


def test_daily_summary_of_an_empty_day(logged_in_client):
    today = logical_today_for(logged_in_client.user)
    section = logged_in_client.get(f"/expenses/partials/daily-summary?date={today}").text
    assert "Hôm nay chưa ghi khoản chi nào." in section
    assert 'href="/expenses"' in section
