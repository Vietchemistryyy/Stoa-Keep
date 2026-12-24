from datetime import UTC, datetime, timedelta

import pytest
from pydantic import ValidationError

from stoa_keep.modules.feedback import service
from stoa_keep.modules.feedback.schemas import FeedbackDraft

NOW = datetime(2026, 12, 23, 12, 0, tzinfo=UTC)


def draft(content="Thêm chế độ tối", kind="idea"):
    return FeedbackDraft(kind=kind, content=content)


@pytest.mark.parametrize("content", ["   ", "a" * 2001])
def test_draft_rejects_blank_or_too_long_content(content):
    with pytest.raises(ValidationError):
        draft(content)


def test_sender_sees_only_own_feedback_newest_first(db_session, make_user):
    sender, other = make_user("sender@example.com"), make_user("other@example.com")
    service.send_feedback(db_session, sender.id, draft("Cũ"), NOW)
    service.send_feedback(db_session, sender.id, draft("Mới"), NOW + timedelta(hours=1))
    service.send_feedback(db_session, other.id, draft("Của người khác"), NOW)
    sent = service.list_sent_feedback(db_session, sender.id)
    assert [message.content for message in sent] == ["Mới", "Cũ"]


def test_twenty_first_feedback_within_a_day_is_refused(db_session, make_user):
    sender, other = make_user("sender@example.com"), make_user("other@example.com")
    for _ in range(20):
        service.send_feedback(db_session, sender.id, draft(), NOW)
    with pytest.raises(service.TooMuchFeedbackError):
        service.send_feedback(db_session, sender.id, draft(), NOW + timedelta(hours=23))
    service.send_feedback(db_session, other.id, draft(), NOW)
    service.send_feedback(db_session, sender.id, draft(), NOW + timedelta(days=1))


def test_handled_feedback_moves_between_lists_and_back(db_session, make_user):
    sender, admin = make_user(), make_user("admin@example.com")
    message = service.send_feedback(db_session, sender.id, draft(), NOW)
    assert service.list_feedback_with_senders(db_session, is_handled=False) == [(message, sender)]
    assert service.count_waiting_feedback(db_session) == 1

    service.set_feedback_handled(db_session, admin, message.id, True, NOW)
    assert service.list_feedback_with_senders(db_session, is_handled=False) == []
    assert service.list_feedback_with_senders(db_session, is_handled=True) == [(message, sender)]
    assert service.count_waiting_feedback(db_session) == 0

    service.set_feedback_handled(db_session, admin, message.id, False)
    assert service.count_waiting_feedback(db_session) == 1


def test_cannot_handle_feedback_that_does_not_exist(db_session, make_user):
    with pytest.raises(service.FeedbackNotFoundError):
        service.set_feedback_handled(db_session, make_user(), 999, True)


def test_deleting_account_deletes_its_feedback(db_session, make_user):
    sender = make_user()
    service.send_feedback(db_session, sender.id, draft())
    db_session.delete(sender)
    db_session.commit()
    assert service.count_waiting_feedback(db_session) == 0


def test_only_admin_is_notified_until_feedback_is_handled(db_session, make_user):
    sender, admin = make_user("sender@example.com"), make_user("admin@example.com")
    admin.is_admin = True
    message = service.send_feedback(db_session, sender.id, draft(), NOW)
    assert service.waiting_notifications(db_session, sender) == []
    assert [item.count for item in service.waiting_notifications(db_session, admin)] == [1]
    service.set_feedback_handled(db_session, admin, message.id, True, NOW)
    assert service.waiting_notifications(db_session, admin) == []


def test_new_feedback_is_pushed_to_other_admins_only(db_session, make_user):
    sender, admin = make_user("sender@example.com"), make_user("admin@example.com")
    sender.is_admin = admin.is_admin = True
    make_user("other@example.com")
    recipient_ids, message = service.new_feedback_push(db_session, sender)
    assert (recipient_ids, message.path) == ([admin.id], "/admin/feedback")


def test_sender_hears_about_the_result_until_they_open_the_page(db_session, make_user):
    sender, admin = make_user("sender@example.com"), make_user("admin@example.com")
    sent = service.send_feedback(db_session, sender.id, draft(), NOW)
    message = service.set_feedback_handled(db_session, admin, sent.id, True, NOW)
    recipient_ids, push = service.feedback_result_push(message)
    assert (recipient_ids, push.body) == ([sender.id], "Thêm chế độ tối")
    assert [item.key for item in service.result_notifications(db_session, sender)] == [push.key]
    assert service.result_notifications(db_session, admin) == []

    service.mark_results_seen(db_session, sender.id)
    assert service.result_notifications(db_session, sender) == []


def test_reopened_or_own_feedback_tells_nobody(db_session, make_user):
    sender, admin = make_user("sender@example.com"), make_user("admin@example.com")
    sent = service.send_feedback(db_session, sender.id, draft(), NOW)
    service.set_feedback_handled(db_session, admin, sent.id, True, NOW)
    reopened = service.set_feedback_handled(db_session, admin, sent.id, False)
    assert service.feedback_result_push(reopened)[0] == []
    own = service.set_feedback_handled(db_session, sender, sent.id, True, NOW)
    assert service.feedback_result_push(own)[0] == []
    assert service.result_notifications(db_session, sender) == []
