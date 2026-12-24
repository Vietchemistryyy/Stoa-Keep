from io import BytesIO

import pytest
from PIL import Image
from sqlmodel import select

from stoa_keep.core.administration import delete_account
from stoa_keep.core.avatars import UserAvatar, get_avatar
from stoa_keep.core.profiles import InvalidProfileError, save_profile
from stoa_keep.core.users import grant_admin


def picture_file(color: str = "red") -> bytes:
    file = BytesIO()
    Image.new("RGB", (600, 400), color).save(file, "PNG")
    return file.getvalue()


def test_name_and_avatar_are_saved_together(db_session, make_user):
    user = make_user()
    save_profile(db_session, user, "  Quốc   Việt ", picture_file())
    db_session.refresh(user)
    assert user.display_name == "Quốc Việt"
    assert get_avatar(db_session, user, user.avatar_version)


def test_saving_only_the_name_keeps_the_avatar(db_session, make_user):
    user = make_user()
    save_profile(db_session, user, "Việt", picture_file())
    version = user.avatar_version
    save_profile(db_session, user, "")
    assert user.display_name is None
    assert get_avatar(db_session, user, version)


def test_new_avatar_replaces_the_old_one(db_session, make_user):
    user = make_user()
    save_profile(db_session, user, "", picture_file("red"))
    first_version = user.avatar_version
    save_profile(db_session, user, "", picture_file("blue"))
    assert user.avatar_version != first_version
    assert get_avatar(db_session, user, first_version) is None
    assert get_avatar(db_session, user, user.avatar_version)
    assert len(db_session.exec(select(UserAvatar)).all()) == 1


def test_broken_picture_keeps_the_current_name_and_avatar(db_session, make_user):
    user = make_user()
    save_profile(db_session, user, "Việt", picture_file())
    version = user.avatar_version
    with pytest.raises(InvalidProfileError):
        save_profile(db_session, user, "Tên mới", b"hong")
    db_session.refresh(user)
    assert user.display_name == "Việt"
    assert get_avatar(db_session, user, version)


def test_too_long_name_does_not_save_the_new_avatar(db_session, make_user):
    user = make_user()
    with pytest.raises(InvalidProfileError):
        save_profile(db_session, user, "a" * 41, picture_file())
    db_session.refresh(user)
    assert user.avatar_version is None


def test_every_problem_is_reported_at_once(db_session, make_user):
    with pytest.raises(InvalidProfileError) as problem:
        save_profile(db_session, make_user(), "a" * 41, b"hong")
    assert problem.value.messages.keys() == {"display_name", "avatar"}


def test_removing_avatar_deletes_the_picture(db_session, make_user):
    user = make_user()
    save_profile(db_session, user, "", remove_avatar=True)
    save_profile(db_session, user, "", picture_file())
    save_profile(db_session, user, "Việt", remove_avatar=True)
    assert user.avatar_version is None
    assert user.display_name == "Việt"
    assert db_session.exec(select(UserAvatar)).all() == []


def test_new_picture_wins_over_removing(db_session, make_user):
    user = make_user()
    save_profile(db_session, user, "", picture_file(), remove_avatar=True)
    assert get_avatar(db_session, user, user.avatar_version)


def test_deleting_the_account_deletes_the_picture(db_session, make_user):
    make_user("admin@example.com")
    admin = grant_admin(db_session, "admin@example.com")
    user = make_user()
    save_profile(db_session, user, "", picture_file())
    delete_account(db_session, admin, user.id)
    db_session.expire_all()
    assert db_session.exec(select(UserAvatar)).all() == []
