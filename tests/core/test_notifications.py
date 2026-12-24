from stoa_keep.core import notifications
from stoa_keep.core.notifications import (
    Notification,
    list_notifications,
    register_notification_source,
)


def test_new_source_appears_without_changing_the_bell(db_session, make_user, monkeypatch):
    monkeypatch.setattr(notifications, "_notification_sources", [])
    user = make_user()
    news = Notification("new-look", "Giao diện mới", "Xem có gì đổi", "/", 1)

    def announce_new_look(session, reader):
        return [news] if reader.id == user.id else []

    register_notification_source(announce_new_look)
    register_notification_source(announce_new_look)  # test tạo app nhiều lần
    assert list_notifications(db_session, user) == [news]
    assert list_notifications(db_session, make_user("other@example.com")) == []
