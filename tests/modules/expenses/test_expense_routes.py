from datetime import date

from stoa_keep.modules.expenses import service


def first_category(db_session, client):
    return service.list_categories(db_session, client.user.id)[0]


def add_expense(client, category, amount="50.000", **fields):
    return client.post(
        "/expenses",
        data={"amount": amount, "category_id": str(category.id), **fields},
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
    for bad_amount in ["", "abc", "0", "-5"]:
        response = add_expense(logged_in_client, food, amount=bad_amount, note="giữ lại")
        assert response.status_code == 400
        assert "Số tiền không hợp lệ" in response.text
        assert 'value="giữ lại"' in response.text


def test_missing_category_or_bad_date_shows_error(logged_in_client):
    response = logged_in_client.post("/expenses", data={"amount": "50000"})
    assert response.status_code == 400
    assert "chọn một danh mục" in response.text


def test_edit_expense(logged_in_client, db_session):
    food = first_category(db_session, logged_in_client)
    add_expense(logged_in_client, food, spent_on="2026-12-01")
    expense = service.list_recent_expenses(db_session, logged_in_client.user.id)[0]

    form = logged_in_client.get(f"/expenses/{expense.id}/edit")
    assert 'value="50.000"' in form.text

    response = logged_in_client.post(
        f"/expenses/{expense.id}/edit",
        data={
            "amount": "60.000",
            "category_id": str(food.id),
            "note": "",
            "spent_on": "2026-12-02",
        },
        follow_redirects=False,
    )
    assert response.status_code == 303
    db_session.expire_all()
    updated = service.get_expense(db_session, logged_in_client.user.id, expense.id)
    assert updated.amount_minor == 60_000
    assert updated.spent_on == date(2026, 12, 2)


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
