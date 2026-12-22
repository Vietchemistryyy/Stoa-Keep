from datetime import date

import pytest

from stoa_keep.core.money import Money
from stoa_keep.modules.expenses import service


@pytest.fixture
def user(make_user):
    return make_user()


@pytest.fixture
def food(db_session, user):
    return service.list_categories(db_session, user.id)[0]


def spend(db_session, user, category, amount, day, currency="VND"):
    return service.create_expense(
        db_session,
        user,
        service.ExpenseDraft(
            category_id=category.id, amount=Money.parse(amount, currency), spent_on=day
        ),
    )


def test_day_summary_totals_only_that_day(db_session, user, food):
    spend(db_session, user, food, "50.000", date(2026, 12, 16))
    spend(db_session, user, food, "30.000", date(2026, 12, 16))
    spend(db_session, user, food, "99.000", date(2026, 12, 17))

    summary = service.day_summary(db_session, user.id, date(2026, 12, 16))
    assert len(summary.expenses) == 2
    assert summary.totals == [Money(80_000, "VND")]


def test_empty_day_has_no_totals(db_session, user):
    summary = service.day_summary(db_session, user.id, date(2026, 12, 16))
    assert summary.expenses == []
    assert summary.totals == []


def test_month_summary_respects_month_boundaries(db_session, user, food):
    spend(db_session, user, food, "1.000", date(2026, 11, 30))  # tháng trước
    spend(db_session, user, food, "10.000", date(2026, 12, 1))  # ngày đầu tháng
    spend(db_session, user, food, "20.000", date(2026, 12, 31))  # ngày cuối tháng
    spend(db_session, user, food, "5.000", date(2027, 1, 1))  # tháng sau

    summary = service.month_summary(db_session, user.id, 2026, 12)
    assert summary.totals == [Money(30_000, "VND")]
    assert [day.day for day in summary.days] == [date(2026, 12, 31), date(2026, 12, 1)]


def test_month_summary_groups_by_day_newest_first(db_session, user, food):
    first = spend(db_session, user, food, "10.000", date(2026, 12, 5))
    second = spend(db_session, user, food, "15.000", date(2026, 12, 5))
    spend(db_session, user, food, "7.000", date(2026, 12, 9))

    summary = service.month_summary(db_session, user.id, 2026, 12)
    ninth, fifth = summary.days
    assert ninth.totals == [Money(7_000, "VND")]
    assert [expense.id for expense in fifth.expenses] == [second.id, first.id]
    assert fifth.totals == [Money(25_000, "VND")]


def test_totals_are_kept_separate_per_currency(db_session, user, food):
    spend(db_session, user, food, "50.000", date(2026, 12, 16))
    spend(db_session, user, food, "12,50", date(2026, 12, 16), currency="USD")
    spend(db_session, user, food, "0,25", date(2026, 12, 16), currency="USD")

    summary = service.month_summary(db_session, user.id, 2026, 12)
    assert summary.totals == [Money(1275, "USD"), Money(50_000, "VND")]


def test_february_and_navigation_between_months(db_session, user):
    february = service.month_summary(db_session, user.id, 2027, 2)
    assert february.previous_month == date(2027, 1, 1)
    assert february.next_month == date(2027, 3, 1)
    december = service.month_summary(db_session, user.id, 2026, 12)
    assert december.next_month == date(2027, 1, 1)


def test_summaries_only_include_own_expenses(db_session, user, food, make_user):
    other = make_user("other@example.com")
    other_food = service.list_categories(db_session, other.id)[0]
    spend(db_session, user, food, "50.000", date(2026, 12, 16))
    spend(db_session, other, other_food, "999.000", date(2026, 12, 16))

    assert service.day_summary(db_session, user.id, date(2026, 12, 16)).totals == [
        Money(50_000, "VND")
    ]
    assert service.month_summary(db_session, user.id, 2026, 12).totals == [Money(50_000, "VND")]


# ---------- Route ----------


def test_month_page_shows_day_groups_and_totals(logged_in_client, db_session):
    user = logged_in_client.user
    food = service.list_categories(db_session, user.id)[0]
    spend(db_session, user, food, "50.000", date(2026, 12, 16))
    spend(db_session, user, food, "25.000", date(2026, 12, 16))
    spend(db_session, user, food, "10.000", date(2026, 11, 2))

    page = logged_in_client.get("/expenses?month=2026-12")
    assert page.status_code == 200
    assert "Tháng 12/2026" in page.text
    assert "75.000 ₫" in page.text
    # Khoản tháng 11 chỉ góp vào con số "Cả tháng trước", không nằm trong danh sách
    assert page.text.count("10.000 ₫") == 1
    assert "Thứ Tư, 16/12/2026" in page.text
    assert 'href="/expenses?month=2026-11"' in page.text
    assert 'href="/expenses?month=2027-01"' in page.text


def test_empty_month_shows_zero_total(logged_in_client):
    page = logged_in_client.get("/expenses?month=2020-01")
    assert "0 ₫" in page.text
    assert "chưa có khoản chi" in page.text


def test_invalid_month_returns_400(logged_in_client):
    assert logged_in_client.get("/expenses?month=2026-13").status_code == 400
    assert logged_in_client.get("/expenses?month=tháng-mười").status_code == 400


def test_day_page(logged_in_client, db_session):
    user = logged_in_client.user
    food = service.list_categories(db_session, user.id)[0]
    spend(db_session, user, food, "50.000", date(2026, 12, 16))

    page = logged_in_client.get("/expenses/day/2026-12-16")
    assert page.status_code == 200
    assert "Chi tiêu ngày 16/12/2026" in page.text
    assert "50.000 ₫" in page.text
    assert logged_in_client.get("/expenses/day/2026-12-32").status_code == 422


# ---------- Thống kê tháng ----------


def test_month_statistics_by_category_and_day(db_session, user):
    categories = service.list_categories(db_session, user.id)
    food, transport, fallback = categories[0], categories[1], categories[-1]
    spend(db_session, user, food, "20.000", date(2026, 12, 1))
    spend(db_session, user, transport, "30.000", date(2026, 12, 1))
    spend(db_session, user, fallback, "50.000", date(2026, 12, 31))
    spend(db_session, user, food, "9,99", date(2026, 12, 2), currency="USD")

    statistics = service.month_statistics(
        service.month_summary(db_session, user.id, 2026, 12), categories, "VND"
    )
    # Nhiều nhất trước, nhưng "Khác" vẫn ở cuối dù lớn nhất
    assert [(share.name, share.percent) for share in statistics.shares] == [
        ("Đi lại", 30),
        ("Ăn uống", 20),
        ("Khác", 50),
    ]
    assert len(statistics.day_bars) == 31
    assert statistics.day_bars[0].height_percent == 100
    assert statistics.day_bars[1].total == Money(0, "VND")


def test_month_statistics_of_empty_month(db_session, user):
    statistics = service.month_statistics(
        service.month_summary(db_session, user.id, 2027, 2),
        service.list_categories(db_session, user.id),
        "VND",
    )
    assert statistics.shares == []
    assert [bar.height_percent for bar in statistics.day_bars] == [0] * 28
