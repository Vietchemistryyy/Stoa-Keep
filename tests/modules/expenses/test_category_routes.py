import re

from stoa_keep.modules.expenses import service


def test_categories_page_requires_login(client):
    response = client.get("/expenses/categories", follow_redirects=False)
    assert response.status_code == 303


def test_categories_page_lists_default_categories(logged_in_client):
    response = logged_in_client.get("/expenses/categories")
    assert response.status_code == 200
    for name in service.DEFAULT_CATEGORIES:
        assert name in response.text


def test_add_edit_archive_category(logged_in_client, db_session):
    user_id = logged_in_client.user.id
    response = logged_in_client.post("/expenses/categories", data={"name": "Cà phê"})
    assert response.status_code == 200
    assert "Cà phê" in response.text

    coffee = service.list_categories(db_session, user_id)[-2]  # đứng ngay trước "Khác"
    logged_in_client.post(
        f"/expenses/categories/{coffee.id}/edit", data={"name": "Trà sữa", "icon": "gift"}
    )
    logged_in_client.post(f"/expenses/categories/{coffee.id}/archive")
    db_session.expire_all()
    archived = service.get_category(db_session, user_id, coffee.id)
    assert archived.name == "Trà sữa"
    assert archived.icon == "gift"
    assert archived.is_archived


def test_invalid_or_duplicate_name_shows_error(logged_in_client):
    empty = logged_in_client.post("/expenses/categories", data={"name": "   "})
    assert empty.status_code == 400
    assert 'id="new-category-message">Bạn chưa nhập tên danh mục.</p>' in empty.text

    too_long = logged_in_client.post("/expenses/categories", data={"name": "a" * 51})
    assert "1 đến 50 ký tự" in too_long.text

    duplicate = logged_in_client.post("/expenses/categories", data={"name": "Ăn uống"})
    assert duplicate.status_code == 400
    assert "Đã có danh mục" in duplicate.text


def test_edit_error_stays_with_its_category(logged_in_client, db_session):
    coffee = service.create_category(db_session, logged_in_client.user.id, "Cà phê")
    response = logged_in_client.post(
        f"/expenses/categories/{coffee.id}/edit", data={"name": "Ăn uống"}
    )
    assert response.status_code == 400
    assert f'id="category-{coffee.id}-message">Đã có danh mục tên' in response.text
    assert response.text.count('aria-invalid="true"') == 1


def test_unknown_category_returns_404(logged_in_client):
    assert logged_in_client.post("/expenses/categories/999999/archive").status_code == 404
    response = logged_in_client.post("/expenses/categories/999999/edit", data={"name": "X"})
    assert response.status_code == 404


def test_deleting_used_category_offers_hiding_or_choosing_where_expenses_go(
    logged_in_client, db_session
):
    user = logged_in_client.user
    food = service.list_categories(db_session, user.id)[0]
    coffee = service.create_category(db_session, user.id, "Cà phê")
    logged_in_client.post("/expenses", data={"amount": "50k", "category_id": str(coffee.id)})
    url = f"/expenses/categories/{coffee.id}/delete"

    page = logged_in_client.get(url)
    assert "Danh mục này đang có 1 khoản chi." in page.text
    assert f'action="/expenses/categories/{coffee.id}/archive"' in page.text
    [chosen] = re.findall(r"<option [^>]*selected>(.*?)</option>", page.text, re.DOTALL)
    assert re.sub(r"<[^>]+>", "", chosen).strip() == "Khác"

    missing_choice = logged_in_client.post(url)
    assert missing_choice.status_code == 400
    assert "Hãy chọn danh mục sẽ nhận các khoản chi này." in missing_choice.text

    response = logged_in_client.post(
        url, data={"replacement_id": str(food.id)}, follow_redirects=False
    )
    assert response.status_code == 303
    db_session.expire_all()
    [expense] = service.list_recent_expenses(db_session, user.id)
    assert expense.category_id == food.id


def test_empty_category_is_deleted_after_simple_confirmation(logged_in_client, db_session):
    coffee = service.create_category(db_session, logged_in_client.user.id, "Cà phê")
    url = f"/expenses/categories/{coffee.id}/delete"
    assert "chưa có khoản chi nào" in logged_in_client.get(url).text
    assert "Cà phê" not in logged_in_client.post(url).text


def test_builtin_categories_can_only_be_hidden(logged_in_client, db_session):
    categories = service.list_categories(db_session, logged_in_client.user.id)
    food, fallback = categories[0], categories[-1]
    page = logged_in_client.get("/expenses/categories").text
    assert f"/expenses/categories/{food.id}/archive" in page
    assert f"/expenses/categories/{food.id}/edit" not in page
    assert f"/expenses/categories/{food.id}/delete" not in page
    assert f"/expenses/categories/{fallback.id}/" not in page

    # Server cũng chặn, không chỉ giấu nút trên trang
    for path in (f"{food.id}/edit", f"{food.id}/delete", f"{fallback.id}/archive"):
        response = logged_in_client.post(f"/expenses/categories/{path}", data={"name": "Tên mới"})
        assert response.status_code == 400
    assert logged_in_client.get(f"/expenses/categories/{food.id}/delete").status_code == 400
