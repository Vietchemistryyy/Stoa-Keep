def carve(client, inscription: str, day_start_hour: int = 4):
    return client.post(
        "/profile/corner",
        data={"inscription": inscription, "day_start_hour": day_start_hour},
        follow_redirects=False,
    )


def test_own_inscription_replaces_the_greeting_until_cleared(logged_in_client):
    logged_in_client.post(
        "/profile/appearance", data={"color_mode": "light", "scene_theme": "christmas"}
    )
    assert carve(logged_in_client, "Hôm nay là đủ").status_code == 303
    for path in ("/", "/expenses", "/reflection"):
        page = logged_in_client.get(path).text
        assert '<p class="inscription">Hôm nay là đủ</p>' in page
        assert '<p class="inscription">Giáng sinh an lành</p>' not in page
    carve(logged_in_client, "")
    assert '<p class="inscription">Giáng sinh an lành</p>' in logged_in_client.get("/").text


def test_inscription_cannot_inject_html(logged_in_client):
    carve(logged_in_client, "<b>x</b>")
    assert "<b>x</b>" not in logged_in_client.get("/").text


def test_wrong_corner_is_explained_and_kept_in_the_form(logged_in_client):
    response = carve(logged_in_client, "a" * 25, day_start_hour=2)
    assert response.status_code == 400
    assert "Câu này dài 25 ký tự, tối đa 24 ký tự." in response.text
    assert f'value="{"a" * 25}"' in response.text
    assert '<option value="2" selected>' in response.text
    assert "Giờ bắt đầu ngày phải từ 0 đến 23." in carve(logged_in_client, "", 24).text
