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
    assert [person.name for person in find_people(db_session, query, set())] == names


def test_locked_and_excluded_people_are_not_suggested(db_session, people):
    locked = people["Hương Trần"]
    locked.locked_at = locked.created_at
    db_session.add(locked)
    db_session.commit()
    assert find_people(db_session, "huong", {people["Minh Hương"].id}) == []


def test_email_matches_come_before_name_matches(db_session, make_user):
    for name, email in [("Lan", "an.nguyen@example.com"), ("An", "lan.pham@example.com")]:
        user = make_user(email)
        user.display_name = name
        db_session.add(user)
    db_session.commit()
    found = [(person.name, person.masked_email) for person in find_people(db_session, "lan", set())]
    assert found == [("An", "lan***@example.com"), ("Lan", "an***@example.com")]


def test_only_the_typed_part_of_an_email_is_shown():
    assert mask_email("minh.tran@gmail.com", "minh.t") == "minh.t***@gmail.com"
    assert mask_email("minh.tran@gmail.com", "minh.tran") == "minh.tran***@gmail.com"
    assert mask_email("minh.tran@gmail.com", "minh.tran@g") == "minh.tran@gmail.com"


def test_email_is_masked():
    assert mask_email("minh.tran@gmail.com") == "mi***@gmail.com"
    assert mask_email("lan@gmail.com") == "l***@gmail.com"
