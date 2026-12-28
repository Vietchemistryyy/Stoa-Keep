import re
from datetime import date

import pytest

from stoa_keep.core.money import Money
from stoa_keep.modules.expenses import service
from stoa_keep.modules.expenses.ledger import search_expenses
from stoa_keep.modules.expenses.pace_chart import build_pace_chart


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
    # Khoản tháng 11 chỉ góp vào con số "Cả tháng 11", không nằm trong danh sách
    assert "Cả tháng 11" in page.text
    assert page.text.count('id="expense-') == 2
    assert 'id="day-2026-12-16"' in page.text
    assert '<span class="ledger-date">16</span>' in page.text
    assert '<span class="ledger-weekday">Thứ Tư</span>' in page.text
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


def test_month_page_can_show_one_category(logged_in_client, db_session, make_user):
    user = logged_in_client.user
    food, transport, *_ = service.list_categories(db_session, user.id)
    spend(db_session, user, food, "50.000", date(2026, 12, 16))
    spend(db_session, user, food, "20.000", date(2026, 12, 17))
    spend(db_session, user, transport, "31.000", date(2026, 12, 16))

    page = logged_in_client.get(f"/expenses?month=2026-12&category={food.id}").text
    assert page.count('id="expense-') == 2
    assert re.search(r"2 khoản, tổng\s+<strong>70.000 ₫</strong>", page)
    # Tổng tháng vẫn là của mọi danh mục
    assert "101.000 ₫" in page

    other_food = service.list_categories(db_session, make_user("other@example.com").id)[0]
    assert logged_in_client.get(f"/expenses?category={other_food.id}").status_code == 404


# ---------- Tìm khoản cũ ----------


def test_search_looks_at_every_month_with_or_without_accents(db_session, user, food):
    transport = service.list_categories(db_session, user.id)[1]
    for note, category, day in [
        ("Bún bò", food, date(2026, 10, 2)),
        ("Bún chả", food, date(2026, 12, 5)),
        ("Đổ xăng", transport, date(2026, 12, 6)),
        (None, transport, date(2026, 12, 7)),
    ]:
        draft = service.ExpenseDraft(category.id, Money(10_000, "VND"), note, day)
        service.create_expense(db_session, user, draft)

    def found(query):
        days = search_expenses(db_session, user.id, query).days
        return [expense.note for day in days for expense in day.expenses]

    assert found("bun") == ["Bún chả", "Bún bò"]
    assert found("BÚN  BÒ") == ["Bún bò"]
    assert found("bùn") == []
    assert found("di lai") == [None, "Đổ xăng"]  # tên danh mục
    assert found("  ") == []


def test_search_totals_include_results_beyond_the_limit(db_session, user, food):
    for day in (1, 2, 3):
        spend(db_session, user, food, "10.000", date(2026, 12, day))
    ledger = search_expenses(db_session, user.id, "ăn uống", limit=2)
    assert (len(ledger.days), ledger.count, ledger.totals) == (2, 3, [Money(30_000, "VND")])


def test_search_only_finds_own_expenses(db_session, user, food, make_user):
    spend(db_session, user, food, "10.000", date(2026, 12, 1))
    other = make_user("other@example.com")
    assert search_expenses(db_session, other.id, "ăn uống").count == 0


# ---------- Thống kê tháng ----------


def test_month_page_shows_how_each_category_changed(logged_in_client, db_session):
    user = logged_in_client.user
    food, transport, home, shopping, *_ = service.list_categories(db_session, user.id)
    for category, amount, day in [
        (food, "10.000", date(2026, 10, 1)),
        (transport, "70.000", date(2026, 10, 1)),
        (shopping, "8.000", date(2026, 10, 1)),
        (food, "25.000", date(2026, 11, 1)),
        (home, "5.000", date(2026, 11, 1)),
        (shopping, "8.000", date(2026, 11, 1)),
    ]:
        spend(db_session, user, category, amount, day)

    page = logged_in_client.get("/expenses?month=2026-11").text
    assert "So với tháng 10" in page
    changes = re.findall(r'class="share-difference">\s*(.*?)\s*</span>', page)
    assert changes == ["Nhiều hơn 15.000 ₫", "Không đổi", "Mới có", "Ít hơn 70.000 ₫"]


def statistics_for(db_session, user, year, month, today):
    summary = service.month_summary(db_session, user.id, year, month)
    previous = service.month_summary(
        db_session, user.id, summary.previous_month.year, summary.previous_month.month
    )
    categories = service.list_categories(db_session, user.id, include_archived=True)
    return service.month_statistics(summary, previous, categories, "VND", today)


def test_month_statistics_by_category(db_session, user):
    categories = service.list_categories(db_session, user.id)
    food, transport, fallback = categories[0], categories[1], categories[-1]
    spend(db_session, user, food, "20.000", date(2026, 12, 1))
    spend(db_session, user, transport, "30.000", date(2026, 12, 1))
    spend(db_session, user, fallback, "50.000", date(2026, 12, 31))
    spend(db_session, user, food, "9,99", date(2026, 12, 2), currency="USD")

    statistics = statistics_for(db_session, user, 2026, 12, today=date(2027, 1, 5))
    # Nhiều nhất trước, nhưng "Khác" vẫn ở cuối dù lớn nhất
    assert [(share.name, share.percent) for share in statistics.shares] == [
        ("Đi lại", 30),
        ("Ăn uống", 20),
        ("Khác", 50),
    ]


def test_each_category_is_compared_with_same_days_of_previous_month(db_session, user):
    food, transport, home, shopping, *_ = service.list_categories(db_session, user.id)
    spend(db_session, user, food, "10.000", date(2026, 11, 4))
    spend(db_session, user, food, "90.000", date(2026, 11, 5))  # sau ngày đem ra so
    spend(db_session, user, transport, "70.000", date(2026, 11, 1))
    spend(db_session, user, shopping, "1.000", date(2026, 11, 20))  # sau ngày đem ra so
    spend(db_session, user, food, "25.000", date(2026, 12, 1))
    spend(db_session, user, home, "5.000", date(2026, 12, 2))

    statistics = statistics_for(db_session, user, 2026, 12, today=date(2026, 12, 4))
    assert [
        (share.name, share.total.amount_minor, share.percent, share.difference.amount_minor)
        for share in statistics.shares
    ] == [
        ("Ăn uống", 25_000, 83, 15_000),
        ("Nhà ở", 5_000, 17, 5_000),
        ("Đi lại", 0, 0, -70_000),
    ]
    assert statistics.difference == Money(-50_000, "VND")


def test_finished_month_compares_categories_with_whole_previous_month(db_session, user, food):
    spend(db_session, user, food, "100.000", date(2026, 10, 31))
    spend(db_session, user, food, "40.000", date(2026, 11, 5))

    [share] = statistics_for(db_session, user, 2026, 11, today=date(2026, 12, 4)).shares
    assert share.difference == Money(-60_000, "VND")


def test_month_without_spending_lists_no_categories_of_previous_month(db_session, user, food):
    spend(db_session, user, food, "40.000", date(2026, 11, 1))
    assert statistics_for(db_session, user, 2026, 12, today=date(2026, 12, 4)).shares == []


def test_running_total_stops_today_and_compares_with_same_day_of_previous_month(
    db_session, user, food
):
    spend(db_session, user, food, "10.000", date(2026, 11, 2))
    spend(db_session, user, food, "90.000", date(2026, 11, 20))
    spend(db_session, user, food, "20.000", date(2026, 12, 1))
    spend(db_session, user, food, "15.000", date(2026, 12, 3))

    statistics = statistics_for(db_session, user, 2026, 12, today=date(2026, 12, 4))
    running_totals = [day.running_total.amount_minor for day in statistics.days]
    assert running_totals == [20_000, 20_000, 35_000, 35_000]
    assert statistics.difference == Money(25_000, "VND")
    assert not statistics.is_whole_month


def test_finished_month_is_compared_with_whole_previous_month(db_session, user, food):
    spend(db_session, user, food, "100.000", date(2026, 10, 31))
    spend(db_session, user, food, "40.000", date(2026, 11, 5))

    statistics = statistics_for(db_session, user, 2026, 11, today=date(2026, 12, 4))
    assert len(statistics.days) == 30
    assert statistics.difference == Money(-60_000, "VND")
    assert statistics.is_whole_month


def test_expense_dated_after_today_is_part_of_running_total(db_session, user, food):
    spend(db_session, user, food, "50.000", date(2026, 12, 20))
    statistics = statistics_for(db_session, user, 2026, 12, today=date(2026, 12, 4))
    assert statistics.days[-1].day == date(2026, 12, 20)
    assert statistics.days[-1].running_total == Money(50_000, "VND")


def test_nothing_to_compare_when_previous_month_is_empty(db_session, user, food):
    spend(db_session, user, food, "50.000", date(2026, 12, 2))
    statistics = statistics_for(db_session, user, 2026, 12, date(2026, 12, 4))
    assert statistics.difference is None
    assert [share.difference for share in statistics.shares] == [None]


def test_empty_months_have_no_chart(db_session, user):
    statistics = statistics_for(db_session, user, 2027, 2, today=date(2027, 2, 10))
    assert statistics.shares == []
    assert build_pace_chart(statistics, day_count=28) is None


def test_chart_line_never_drops(db_session, user, food):
    spend(db_session, user, food, "10.000", date(2026, 12, 1))
    spend(db_session, user, food, "80.000", date(2026, 12, 3))
    spend(db_session, user, food, "5.000", date(2026, 12, 4))
    statistics = statistics_for(db_session, user, 2026, 12, today=date(2026, 12, 6))

    chart = build_pace_chart(statistics, day_count=31)
    # Trục y của SVG hướng xuống, nên tổng tăng thì y giảm, kể cả ở các điểm điều khiển
    numbers = [float(number) for number in re.findall(r"[\d.]+", chart.line)]
    y_values = numbers[1::2]
    assert y_values == sorted(y_values, reverse=True)
    assert chart.previous_line == ""


def test_chart_waits_until_there_are_three_spending_days(db_session, user, food):
    today = date(2026, 12, 6)
    spend(db_session, user, food, "10.000", date(2026, 12, 1))
    spend(db_session, user, food, "20.000", date(2026, 12, 2))
    statistics = statistics_for(db_session, user, 2026, 12, today)
    assert build_pace_chart(statistics, day_count=31) is None

    # Tháng trước đủ dày thì so sánh đã có ý nghĩa, dù tháng này mới bắt đầu
    for day in (3, 9, 15):
        spend(db_session, user, food, "10.000", date(2026, 11, day))
    statistics = statistics_for(db_session, user, 2026, 12, today)
    assert build_pace_chart(statistics, day_count=31) is not None
