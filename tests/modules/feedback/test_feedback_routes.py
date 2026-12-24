import pytest

from stoa_keep.core.users import grant_admin
from stoa_keep.modules.feedback import service
from stoa_keep.modules.feedback.schemas import FeedbackDraft


@pytest.fixture
def admin_client(logged_in_client, db_session):
    grant_admin(db_session, logged_in_client.user.email)
    return logged_in_client


@pytest.fixture
def message(db_session, make_user):
    sender = make_user("sender@example.com")
    return service.send_feedback(
        db_session,
        sender.id,
        FeedbackDraft(kind="problem", content="Nút <b>Lưu</b> bị kẹt"),
    )


def send(client, content="Thêm chế độ tối", kind="idea"):
    return client.post("/feedback", data={"kind": kind, "content": content}, follow_redirects=False)


@pytest.mark.parametrize("path", ["/feedback", "/admin/feedback"])
def test_visitor_is_redirected_to_login(path, client):
    response = client.get(path, follow_redirects=False)
    assert response.headers["location"] == f"/login?next={path}"


def test_account_menu_links_to_feedback(logged_in_client):
    assert 'href="/feedback"' in logged_in_client.get("/").text


def test_page_says_who_will_read_the_feedback(logged_in_client):
    page = logged_in_client.get("/feedback").text
    assert "Admin sẽ thấy nội dung này cùng tên và email của bạn" in page
    assert "Bạn chưa gửi góp ý nào" in page


def test_sent_feedback_appears_with_its_state(logged_in_client, db_session):
    assert send(logged_in_client).status_code == 303
    page = logged_in_client.get("/feedback").text
    assert "Thêm chế độ tối" in page
    assert "Đang chờ" in page
    sent = service.list_sent_feedback(db_session, logged_in_client.user.id)[0]
    service.set_feedback_handled(db_session, logged_in_client.user, sent.id, True)
    assert "Đã xử lý" in logged_in_client.get("/feedback").text


@pytest.mark.parametrize(
    ("content", "problem"),
    [("  ", "Bạn chưa viết góp ý."), ("a" * 2001, "Góp ý tối đa 2.000 ký tự.")],
)
def test_invalid_content_is_explained_and_choice_is_kept(content, problem, logged_in_client):
    response = send(logged_in_client, content, kind="problem")
    assert response.status_code == 400
    assert f'id="content-text-message">{problem}</p>' in response.text
    assert 'value="problem" checked' in response.text


def test_line_break_counts_as_one_character(logged_in_client):
    assert send(logged_in_client, "a\r\n" * 999 + "a").status_code == 303


def test_too_much_feedback_keeps_what_was_typed(logged_in_client):
    for _ in range(20):
        send(logged_in_client)
    response = send(logged_in_client, "Góp ý thứ hai mươi mốt")
    assert response.status_code == 429
    assert "Bạn đã gửi 20 góp ý trong 24 giờ qua" in response.text
    assert "Góp ý thứ hai mươi mốt</textarea>" in response.text


def test_admin_reads_escaped_feedback_with_sender(admin_client, message):
    page = admin_client.get("/admin/feedback").text
    assert "Nút &lt;b&gt;Lưu&lt;/b&gt; bị kẹt" in page
    assert "sender@example.com" in page
    assert "1 góp ý đang chờ" in page


def test_admin_marks_feedback_handled_and_reopens_it(admin_client, message, db_session):
    for is_handled in (True, False):
        response = admin_client.post(
            f"/admin/feedback/{message.id}/handled",
            data={"is_handled": is_handled},
            follow_redirects=False,
        )
        assert response.headers["location"] == "/admin/feedback"
        db_session.refresh(message)
        assert (message.handled_at is not None) == is_handled


def test_missing_feedback_is_not_found(admin_client):
    response = admin_client.post("/admin/feedback/999/handled", data={"is_handled": True})
    assert response.status_code == 404


def test_admin_page_links_to_feedback_and_loads_the_count(admin_client, message):
    page = admin_client.get("/admin").text
    assert 'href="/admin/feedback"' in page
    assert 'hx-get="/feedback/partials/waiting-count"' in page
    assert "1 góp ý đang chờ" in admin_client.get("/feedback/partials/waiting-count").text


@pytest.mark.parametrize("path", ["/admin/feedback", "/feedback/partials/waiting-count"])
def test_normal_user_gets_404_from_admin_routes(path, logged_in_client, message):
    page = logged_in_client.get(path)
    assert page.status_code == 404
    assert "bị kẹt" not in page.text
