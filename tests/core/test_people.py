from datetime import UTC, datetime, timedelta

import pytest

from stoa_keep.core.people import find_people, mask_email
from stoa_keep.core.users import User


@pytest.fixture
def people(db_session, make_user) -> dict[str, User]:
    people = {}
    for name, email in [
        ("Hương Trần", "huong.tran@example.com"),
        ("Minh Hương", "mh@example.com"),
        ("Đức", "duc@example.com"),
    ]:
        people[name] = make_user(email)
        people[name].display_name = name
        db_session.add(people[name])
    db_session.commit()
    return people


@pytest.mark.parametrize(
    ("query", "names"),
    [
        ("huong", ["Hương Trần", "Minh Hương"]),  # tên bắt đầu bằng chữ đang gõ đứng trước
        ("HƯƠNG t", ["Hương Trần"]),
        ("đu", ["Đức"]),
        ("h", []),  # chưa đủ 2 ký tự
        ("example", []),  # chỉ khớp phần đầu email, không khớp tên miền
        ("MH@", ["Minh Hương"]),
        ("mh", []),  # email cần từ 3 ký tự
        ("huong.tran@example.com", ["Hương Trần"]),
    ],
)
def test_people_are_found_by_name_or_start_of_email(db_session, people, query, names):
    assert [
        person.name for person in find_people(db_session, people["Đức"].id, query, set())
    ] == names


def test_locked_and_excluded_people_are_not_suggested(db_session, people):
    locked = people["Hương Trần"]
    locked.locked_at = locked.created_at
    db_session.add(locked)
    db_session.commit()
    assert find_people(db_session, people["Đức"].id, "huong", {people["Minh Hương"].id}) == []


def test_email_matches_come_before_name_matches(db_session, make_user):
    for name, email in [("Lan", "an.nguyen@example.com"), ("An", "lan.pham@example.com")]:
        user = make_user(email)
        user.display_name = name
        db_session.add(user)
    db_session.commit()
    people = find_people(db_session, user.id, "lan", set())
    found = [(person.name, person.masked_email) for person in people]
    assert found == [("An", "lan***@example.com"), ("Lan", "an***@example.com")]


def test_only_the_typed_part_of_an_email_is_shown():
    assert mask_email("minh.tran@gmail.com", "minh.t") == "minh.t***@gmail.com"
    assert mask_email("minh.tran@gmail.com", "minh.tran") == "minh.tran***@gmail.com"
    assert mask_email("minh.tran@gmail.com", "minh.tran@g") == "minh.tran@gmail.com"


def test_email_is_masked():
    assert mask_email("minh.tran@gmail.com") == "mi***@gmail.com"
    assert mask_email("lan@gmail.com") == "l***@gmail.com"


NOON = datetime(2026, 12, 25, 5, tzinfo=UTC)


def names_found(db_session, searcher, query, now=NOON) -> list[str]:
    return [person.name for person in find_people(db_session, searcher.id, query, set(), now)]


def miss_many_times(db_session, searcher, count: int) -> None:
    for number in range(count):
        assert names_found(db_session, searcher, f"{number:02d}-khong-co-ai") == []


def test_guessing_emails_stops_working_after_30_misses(db_session, people):
    searcher = people["Đức"]
    miss_many_times(db_session, searcher, 29)
    assert names_found(db_session, searcher, "mh@") == ["Minh Hương"]
    assert names_found(db_session, searcher, "mhx") == []
    assert names_found(db_session, searcher, "mh@") == []
    assert names_found(db_session, searcher, "minh") == ["Minh Hương"]  # tên thì vẫn tìm được
    assert names_found(db_session, people["Hương Trần"], "mh@") == ["Minh Hương"]
    next_day = NOON + timedelta(days=1)
    assert names_found(db_session, searcher, "mh@", next_day) == ["Minh Hương"]


def test_typing_one_unknown_email_counts_as_one_miss(db_session, people):
    searcher, email = people["Đức"], "quynh.chua.co.tai.khoan@example.com"
    for length in range(1, len(email) + 1):
        assert names_found(db_session, searcher, email[:length]) == []
    miss_many_times(db_session, searcher, 28)
    assert names_found(db_session, searcher, "mh@") == ["Minh Hương"]


def test_searches_that_find_someone_are_never_limited(db_session, people):
    for _ in range(40):
        assert names_found(db_session, people["Đức"], "mh@") == ["Minh Hương"]
