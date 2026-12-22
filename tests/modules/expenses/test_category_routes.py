from stoa_keep.modules.expenses import service


def test_categories_page_requires_login(client):
    response = client.get("/expenses/categories", follow_redirects=False)
    assert response.status_code == 303


def test_categories_page_lists_default_categories(logged_in_client):
    response = logged_in_client.get("/expenses/categories")
    assert response.status_code == 200
    for name in service.DEFAULT_CATEGORY_NAMES:
        assert name in response.text


def test_add_rename_archive_category(logged_in_client, db_session):
    user_id = logged_in_client.user.id
    response = logged_in_client.post("/expenses/categories", data={"name": "Cà phê"})
    assert response.status_code == 200
    assert "Cà phê" in response.text

    coffee = service.list_categories(db_session, user_id)[-1]
    logged_in_client.post(f"/expenses/categories/{coffee.id}/rename", data={"name": "Trà sữa"})
    logged_in_client.post(f"/expenses/categories/{coffee.id}/archive")
    db_session.expire_all()
    archived = service.get_category(db_session, user_id, coffee.id)
    assert archived.name == "Trà sữa"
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


def test_rename_error_stays_with_its_category(logged_in_client, db_session):
    transport = service.list_categories(db_session, logged_in_client.user.id)[1]
    response = logged_in_client.post(
        f"/expenses/categories/{transport.id}/rename", data={"name": "Ăn uống"}
    )
    assert response.status_code == 400
    assert f'id="category-{transport.id}-message">Đã có danh mục tên' in response.text
    assert response.text.count('aria-invalid="true"') == 1


def test_unknown_category_returns_404(logged_in_client):
    assert logged_in_client.post("/expenses/categories/999999/archive").status_code == 404
    response = logged_in_client.post("/expenses/categories/999999/rename", data={"name": "X"})
    assert response.status_code == 404
