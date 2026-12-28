from datetime import date

import pytest

from stoa_keep.core.money import Money
from stoa_keep.modules.expenses import service
from stoa_keep.modules.expenses.quick_entry import (
    QuickEntryError,
    draft_from_line,
    frequent_expenses,
    guess_category,
    parse_quick_entry,
)

TODAY = date(2026, 12, 28)  # Thứ Hai


@pytest.fixture
def user(make_user):
    return make_user()


def spend(db_session, user, note, category_name="Ăn uống", amount=45_000, day=TODAY):
    categories = service.list_categories(db_session, user.id, include_archived=True)
    category = next(item for item in categories if item.name == category_name)
    draft = service.ExpenseDraft(category.id, Money(amount, "VND"), note, day)
    return service.create_expense(db_session, user, draft)


@pytest.mark.parametrize(
    ("line", "amount", "note"),
    [
        ("bún bò 45k", 45_000, "Bún bò"),
        ("45k bún bò", 45_000, "Bún bò"),
        ("Cơm tấm 45.000", 45_000, "Cơm tấm"),
        ("cơm 45,000đ", 45_000, "Cơm"),
        ("cơm 45000 ₫", 45_000, "Cơm"),
        ("áo 1tr2", 1_200_000, "Áo"),
        ("áo 1tr250", 1_250_000, "Áo"),
        ("áo 1,2 triệu", 1_200_000, "Áo"),
        ("nhà 2 trieu", 2_000_000, "Nhà"),
        ("nhà 2 triệu rưỡi", 2_500_000, "Nhà"),
        ("trà đá 4k5", 4_500, "Trà đá"),
        ("tủ lạnh 1.250k", 1_250_000, "Tủ lạnh"),
        ("tủ lạnh 4.500k, trả góp", 4_500_000, "Tủ lạnh trả góp"),
        ("kẹo 0.500k", 500, "Kẹo"),
        ("áo 1tr200k", 1_200_000, "Áo"),
        ("áo 1 triệu 200 nghìn", 1_200_000, "Áo"),
        ("đất 1,2 tỷ", 1_200_000_000, "Đất"),
        ("cơm 50.000 VNĐ", 50_000, "Cơm"),
        ("cơm ₫50.000", 50_000, "Cơm"),
        ("gửi xe 5 nghìn", 5_000, "Gửi xe"),
        ("kẹo 500đ", 500, "Kẹo"),
        ("45k", 45_000, ""),
        ("  phở -  50k ", 50_000, "Phở"),
        # Số lượng và số trong tên không phải số tiền
        ("2 ly cà phê 58k", 58_000, "2 ly cà phê"),
        ("2 trà sữa 60k", 60_000, "2 trà sữa"),
        ("3 đĩa cơm 90k", 90_000, "3 đĩa cơm"),
        ("1 đồng hồ 500k", 500_000, "1 đồng hồ"),
        ("vé 5$ 120k", 120_000, "Vé 5$"),
        ("chạy 5km 20k", 20_000, "Chạy 5km"),
        ("gạch 2000 viên 500k", 500_000, "Gạch 2000 viên"),
        ("iphone 15 20tr", 20_000_000, "Iphone 15"),
    ],
)
def test_amount_and_note_are_read_from_the_line(line, amount, note):
    entry = parse_quick_entry(line, "VND", TODAY)
    assert (entry.amount, entry.note, entry.spent_on) == (Money(amount, "VND"), note, None)


@pytest.mark.parametrize(
    ("line", "day"),
    [
        ("phở 50k hôm nay", date(2026, 12, 28)),
        ("phở 50k hôm qua", date(2026, 12, 27)),
        ("hom qua phở 50k", date(2026, 12, 27)),
        ("phở hôm kia 50k", date(2026, 12, 26)),
        ("phở 50k thứ hai", date(2026, 12, 28)),
        ("phở 50k thứ 5", date(2026, 12, 24)),
        ("phở 50k chủ nhật", date(2026, 12, 27)),
        ("phở 50k 24/12", date(2026, 12, 24)),
        ("phở 50k 30/12", date(2025, 12, 30)),
        ("phở 50k 30/12/2026", date(2026, 12, 30)),
        ("phở 50k ngày 3", date(2026, 12, 3)),
        ("phở 50k ngày 30", date(2026, 11, 30)),
    ],
)
def test_day_is_read_from_the_line_and_left_out_of_the_note(line, day):
    entry = parse_quick_entry(line, "VND", TODAY)
    assert (entry.spent_on, entry.note, entry.amount.amount_minor) == (day, "Phở", 50_000)


def test_impossible_day_stays_in_the_note():
    entry = parse_quick_entry("phở 50k 31/2", "VND", TODAY)
    assert (entry.spent_on, entry.note) == (None, "Phở 31/2")


@pytest.mark.parametrize(
    ("line", "problem"),
    [
        ("", "chưa gõ gì"),
        ("bún bò", "Chưa thấy số tiền"),
        ("bún bò 45", "Chưa thấy số tiền"),
        ("bún bò 0k", "Chưa thấy số tiền"),
        ("bún 45.00", "Chưa thấy số tiền"),
        ("cơm 45k trà 20k", "hai số tiền"),
        ("cơm 45k 20k", "hai số tiền"),
        ("áo 1,5tr2", "Chưa thấy số tiền"),
        ("cà phê 5$", "Chưa thấy số tiền"),
        ("cơm 45000 trà 20000", "hai số tiền"),
    ],
)
def test_unclear_amount_is_never_guessed(line, problem):
    with pytest.raises(QuickEntryError, match=problem):
        parse_quick_entry(line, "VND", TODAY)


def test_other_currencies_keep_their_decimals():
    assert parse_quick_entry("coffee 4,50", "USD", TODAY).amount == Money(450, "USD")
    entry = parse_quick_entry("coffee $4.50", "USD", TODAY)
    assert (entry.amount, entry.note) == (Money(450, "USD"), "Coffee")
    assert parse_quick_entry("laptop 1k", "USD", TODAY).amount == Money(100_000, "USD")


@pytest.mark.parametrize(
    ("note", "category_name"),
    [
        ("Bún bò", "Ăn uống"),
        ("bun bo", "Ăn uống"),
        ("Tiền nước", "Nhà ở"),
        ("Đổ xăng", "Đi lại"),
        ("Mua thuốc", "Sức khỏe"),
        ("Mua điện thoại", "Mua sắm"),
        ("Phòng khám răng", "Sức khỏe"),
        ("Sách", "Học tập"),
        ("Sạch sẽ", "Khác"),
        ("giải trí cuối tuần", "Giải trí"),
        ("Thuê bao", "Khác"),
        ("", "Khác"),
    ],
)
def test_category_is_guessed_from_familiar_words(db_session, user, note, category_name):
    assert guess_category(db_session, user.id, note).name == category_name


def test_last_choice_for_the_same_note_wins(db_session, user):
    spend(db_session, user, "Cà phê", "Ăn uống")
    spend(db_session, user, "Cà phê", "Giải trí")
    assert guess_category(db_session, user.id, "ca phe").name == "Giải trí"


def test_own_category_name_is_recognized(db_session, user):
    service.create_category(db_session, user.id, "Trà sữa")
    assert guess_category(db_session, user.id, "2 ly trà sữa").name == "Trà sữa"


def test_hidden_category_and_other_users_history_are_not_used(db_session, user, make_user):
    spend(db_session, user, "Netflix", "Học tập")
    study = guess_category(db_session, user.id, "Netflix")
    assert study.name == "Học tập"
    service.set_category_archived(db_session, user.id, study.id, archived=True)
    assert guess_category(db_session, user.id, "Netflix").name == "Giải trí"
    other = make_user("other@example.com")
    spend(db_session, other, "Quán ruột", "Ăn uống")
    assert guess_category(db_session, user.id, "Quán ruột").name == "Khác"


def test_chosen_category_and_day_win_over_the_guess(db_session, user):
    category = service.list_categories(db_session, user.id)[3]
    chosen_day = date(2026, 12, 1)
    draft = draft_from_line(db_session, user, "phở 50k hôm qua", category.id, chosen_day)
    assert (draft.category_id, draft.spent_on, draft.note) == (category.id, chosen_day, "Phở")


def test_frequent_expenses_are_recent_repeated_notes(db_session, user, make_user):
    for amount in (40_000, 45_500):
        spend(db_session, user, "Cơm trưa", amount=amount)
    for day in (date(2026, 12, 1), date(2026, 12, 8), date(2026, 12, 15)):
        spend(db_session, user, "Gạch 2000 viên", "Khác", 60_000, day)
    spend(db_session, user, "Khám răng", "Sức khỏe")  # mới một lần
    other = make_user("other@example.com")
    for _ in range(2):
        spend(db_session, user, "Vé xe về quê", "Đi lại", day=date(2026, 9, 1))  # đã lâu
        spend(db_session, other, "Của người khác")

    found = frequent_expenses(db_session, user, TODAY)
    assert [item.line for item in found] == ["Gạch 2000 viên 60.000đ", "Cơm trưa 45.500đ"]
    # Bấm nút là điền đúng khoản đó
    entry = parse_quick_entry(found[0].line, "VND", TODAY)
    assert (entry.note, entry.amount) == ("Gạch 2000 viên", Money(60_000, "VND"))
