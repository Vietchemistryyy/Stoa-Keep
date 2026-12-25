"""Mọi thao tác đều phải báo kết quả cho người dùng (docs/architecture.md)."""

import re
from pathlib import Path

import stoa_keep
from stoa_keep.core.auth import SESSION_COOKIE_NAME

# Form không cần câu báo, vì kết quả đã hiện ngay trước mắt
FORMS_WITHOUT_NOTICE = {
    '"/login"',  # vào được trong app
    '"/signup"',  # sang trang nhập mã, hoặc vào được trong app
    '"/forgot-password"',  # sang trang nhập mã, trang đó nói mã đang được gửi
    '"/admin/scenes/preview"',  # thanh "Đang xem thử" ở cuối màn hình
    '"/scene-preview/stop"',  # thanh đó biến mất
    '"/groups/direct"',  # cuộc chat riêng mở ra
}


def test_every_form_that_changes_data_reports_the_result():
    silent_forms = []
    for template in sorted(Path(stoa_keep.__file__).parent.rglob("templates/**/*.html")):
        if "groups" in template.parts and template.name in {
            "_befriend_button.html",  # nút đổi thành "Đã gửi lời mời" ngay cạnh tên
            "_chat_list_choices.html",
            "_conversation.html",
            "_favorite_button.html",
            "_message.html",
            "_reactions.html",
        }:
            continue  # kết quả hiện ngay tại chỗ
        for form in re.findall(r'<form method="post".*?>\n', template.read_text("utf-8")):
            action = form.partition("action=")[2]
            is_exempt = any(action.startswith(address) for address in FORMS_WITHOUT_NOTICE)
            # Bài suy ngẫm tự lưu và có dòng trạng thái ngay trong form
            is_reflection = "reflection" in template.parts
            if "data-saved-message=" not in form and not is_exempt and not is_reflection:
                silent_forms.append(f"{template.name}: {form.strip()}")
    assert silent_forms == []


def test_login_page_explains_an_expired_session(client):
    assert "Phiên đăng nhập trước đã hết" not in client.get("/login").text
    client.cookies.set(SESSION_COOKIE_NAME, "phien-da-het")
    assert "Phiên đăng nhập trước đã hết" in client.get("/login").text


def test_signup_page_explains_an_expired_signup(client):
    assert "Lần đăng ký trước đã hết hạn" in client.get("/signup?expired=true").text
