import json
import re
from datetime import date

from stoa_keep.modules.expenses import service


def first_category(db_session, client):
    return service.list_categories(db_session, client.user.id)[0]


def add_expense(client, category, amount="50.000", note="", **fields):
    return client.post(
        "/expenses",
        data={"line": f"{note} {amount}", "category_id": str(category.id), **fields},
        follow_redirects=False,
    )


def test_expenses_page_requires_login(client):
    assert client.get("/expenses", follow_redirects=False).status_code == 303


def test_record_expense_redirects_and_shows_it(logged_in_client, db_session):
    food = first_category(db_session, logged_in_client)
    response = add_expense(logged_in_client, food, amount="45k", note="Bún chả")
    assert response.status_code == 303
    assert response.headers["location"] == "/expenses"

    page = logged_in_client.get("/expenses")
    assert "45.000 ₫" in page.text
    assert "Bún chả" in page.text


def test_invalid_amount_keeps_form_and_shows_error(logged_in_client, db_session):
    food = first_category(db_session, logged_in_client)
    for bad_amount in ["abc", "0", "-5", "45"]:
        response = add_expense(logged_in_client, food, amount=bad_amount, note="giữ lại")
        assert response.status_code == 400
        assert "Chưa thấy số tiền" in response.text
        assert f'value="giữ lại {bad_amount}"' in response.text
    assert service.list_recent_expenses(db_session, logged_in_client.user.id) == []


def test_empty_line_is_rejected(logged_in_client):
    response = logged_in_client.post("/expenses", data={"line": "  "})
    assert response.status_code == 400
    assert 'id="line-message">Bạn chưa gõ gì. Ví dụ: bún bò 45k.</p>' in response.text


def test_every_wrong_field_gets_its_own_message(logged_in_client):
    data = {"line": "a" * 501, "category_id": "abc", "spent_on": "31/02/2026"}
    response = logged_in_client.post("/expenses", data=data)
    assert response.status_code == 400
    assert 'id="line-message">Dòng này dài quá 500 ký tự.</p>' in response.text
    assert 'id="category-message">Hãy chọn một danh mục.</p>' in response.text
    assert 'id="spent_on-message">Ngày chưa đúng. Viết theo kiểu 22/12/2026.</p>' in response.text


def test_unusable_category_is_reported_under_category(logged_in_client, db_session):
    food = first_category(db_session, logged_in_client)
    service.set_category_archived(db_session, logged_in_client.user.id, food.id, archived=True)
    response = add_expense(logged_in_client, food)
    assert response.status_code == 400
    assert 'id="category-message">Danh mục này đã ẩn' in response.text


def test_edit_expense(logged_in_client, db_session):
    food = first_category(db_session, logged_in_client)
    add_expense(logged_in_client, food, spent_on="1/12/2026")
    expense = service.list_recent_expenses(db_session, logged_in_client.user.id)[0]

    form = logged_in_client.get(f"/expenses/{expense.id}/edit")
    assert 'value="50.000"' in form.text
    assert 'value="01/12/2026"' in form.text

    response = logged_in_client.post(
        f"/expenses/{expense.id}/edit",
        data={
            "amount": "60.000",
            "category_id": str(food.id),
            "note": "",
            "spent_on": "02/12/2026",
        },
        follow_redirects=False,
    )
    assert response.status_code == 303
    db_session.expire_all()
    updated = service.get_expense(db_session, logged_in_client.user.id, expense.id)
    assert updated.amount_minor == 60_000
    assert updated.spent_on == date(2026, 12, 2)


def test_edit_without_date_is_rejected_and_changes_nothing(logged_in_client, db_session):
    food = first_category(db_session, logged_in_client)
    add_expense(logged_in_client, food, amount="50k")
    expense = service.list_recent_expenses(db_session, logged_in_client.user.id)[0]

    response = logged_in_client.post(
        f"/expenses/{expense.id}/edit",
        data={"amount": "60k", "category_id": str(food.id), "spent_on": ""},
    )
    assert response.status_code == 400
    assert 'id="edit-spent_on-message">Bạn chưa chọn ngày.</p>' in response.text
    db_session.refresh(expense)
    assert expense.amount_minor == 50_000


def test_delete_needs_confirmation_page_then_post(logged_in_client, db_session):
    food = first_category(db_session, logged_in_client)
    add_expense(logged_in_client, food)
    expense = service.list_recent_expenses(db_session, logged_in_client.user.id)[0]

    confirm = logged_in_client.get(f"/expenses/{expense.id}/delete")
    assert confirm.status_code == 200
    assert "Xóa khoản chi này?" in confirm.text
    # Mở trang xác nhận chưa xóa gì
    assert service.list_recent_expenses(db_session, logged_in_client.user.id)

    response = logged_in_client.post(f"/expenses/{expense.id}/delete", follow_redirects=False)
    assert response.status_code == 303
    assert service.list_recent_expenses(db_session, logged_in_client.user.id) == []


def test_unknown_expense_returns_404(logged_in_client):
    assert logged_in_client.get("/expenses/999999/edit").status_code == 404
    assert logged_in_client.get("/expenses/999999/delete").status_code == 404
    assert logged_in_client.post("/expenses/999999/delete").status_code == 404


# ---------- Hoàn tác xóa ----------


def test_undo_brings_back_deleted_expense_even_in_hidden_category(logged_in_client, db_session):
    user_id = logged_in_client.user.id
    food = first_category(db_session, logged_in_client)
    add_expense(logged_in_client, food, amount="45k", note="Bún 'chả'", spent_on="1/12/2026")
    [expense] = service.list_recent_expenses(db_session, user_id)
    page = logged_in_client.get("/expenses?month=2026-12").text
    # Dữ liệu trang sẽ gửi lại khi bấm "Hoàn tác"
    [undo_text] = re.findall(r"data-undo='([^']*)'", page)
    undo_data = json.loads(undo_text)

    service.set_category_archived(db_session, user_id, food.id, archived=True)
    logged_in_client.post(f"/expenses/{expense.id}/delete")
    assert service.list_recent_expenses(db_session, user_id) == []

    response = logged_in_client.post("/expenses/restore", data=undo_data, follow_redirects=False)
    assert response.status_code == 303
    # Bấm hai lần hay gửi lại vì mất mạng vẫn chỉ có một khoản
    response = logged_in_client.post("/expenses/restore", data=undo_data, follow_redirects=False)
    assert response.status_code == 303
    [restored] = service.list_recent_expenses(db_session, user_id)
    assert restored.amount_minor == 45_000
    assert restored.category_id == food.id
    assert restored.note == "Bún 'chả'"
    assert restored.spent_on == date(2026, 12, 1)


def test_undo_rejects_wrong_data_and_other_users_category(logged_in_client, db_session, make_user):
    food = first_category(db_session, logged_in_client)
    other_food = service.list_categories(db_session, make_user("other@example.com").id)[0]
    valid = {
        "amount": "45.000",
        "currency": "VND",
        "category_id": str(food.id),
        "spent_on": "01/12/2026",
        "created_at": "2026-12-01T05:00:00+00:00",
    }
    for change in (
        {"amount": "abc"},
        {"currency": "XYZ"},
        {"spent_on": "31/02/2026"},
        {"category_id": str(other_food.id)},
    ):
        assert logged_in_client.post("/expenses/restore", data=valid | change).status_code == 400
    assert service.list_recent_expenses(db_session, logged_in_client.user.id) == []


def test_undo_without_valid_created_at_is_rejected(logged_in_client, db_session):
    food = first_category(db_session, logged_in_client)
    data = {
        "amount": "45.000",
        "currency": "VND",
        "category_id": str(food.id),
        "spent_on": "01/12/2026",
    }
    for created_at in ({}, {"created_at": "hôm qua"}):
        response = logged_in_client.post("/expenses/restore", data=data | created_at)
        assert response.status_code == 422
    assert service.list_recent_expenses(db_session, logged_in_client.user.id) == []


def test_page_can_say_how_much_was_spent_today_after_saving(logged_in_client, db_session):
    food = first_category(db_session, logged_in_client)
    add_expense(logged_in_client, food, amount="50k")
    add_expense(logged_in_client, food, amount="70k")
    page = logged_in_client.get("/expenses").text
    assert 'data-saved-detail="Hôm nay đã chi 120.000 ₫."' in page


# ---------- Gõ một dòng ----------


def test_line_alone_is_enough_to_record_an_expense(logged_in_client, db_session):
    response = logged_in_client.post("/expenses", data={"line": "đổ xăng 1/12/2026 60k"})
    assert response.status_code == 200
    [expense] = service.list_recent_expenses(db_session, logged_in_client.user.id)
    category = service.get_category(db_session, logged_in_client.user.id, expense.category_id)
    assert (expense.note, expense.amount_minor, category.name) == ("Đổ xăng", 60_000, "Đi lại")
    assert expense.spent_on == date(2026, 12, 1)


def test_preview_shows_how_the_line_is_understood(logged_in_client, db_session):
    path = "/expenses/partials/quick-entry"
    preview = logged_in_client.post(path, data={"line": "bún bò 45k hôm qua"}).text
    assert "Bún bò, 45.000 ₫" in preview
    assert "Ăn uống, hôm qua" in preview
    assert "Chưa thấy số tiền" in logged_in_client.post(path, data={"line": "bún bò"}).text
    assert logged_in_client.post(path, data={"line": ""}).text.strip() == ""
    assert service.list_recent_expenses(db_session, logged_in_client.user.id) == []


def test_frequent_expense_fills_the_line_without_javascript(logged_in_client, db_session):
    food = first_category(db_session, logged_in_client)
    for _ in range(2):
        add_expense(logged_in_client, food, amount="45k", note="Cơm trưa")
    page = logged_in_client.get("/expenses").text
    [link] = re.findall(r'href="(/expenses\?line=[^"]*)"', page)
    assert 'value="Cơm trưa 45.000đ"' in logged_in_client.get(link).text
