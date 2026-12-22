from sqlmodel import Session

from stoa_keep import cli
from stoa_keep.core.db import get_engine
from stoa_keep.core.users import get_user_by_email


def answer_prompts(monkeypatch, email, passwords):
    monkeypatch.setattr("builtins.input", lambda prompt: email)
    answers = iter(passwords)
    monkeypatch.setattr(cli.getpass, "getpass", lambda prompt: next(answers))


def test_create_user_command(migrated_database, monkeypatch, capsys, password):
    answer_prompts(monkeypatch, "viet@example.com", [password, password])
    assert cli.main(["create-user"]) == 0
    assert "viet@example.com" in capsys.readouterr().out
    assert password not in capsys.readouterr().out
    with Session(get_engine()) as session:
        assert get_user_by_email(session, "viet@example.com") is not None


def test_create_user_command_rejects_mismatched_passwords(migrated_database, monkeypatch, password):
    answer_prompts(monkeypatch, "viet@example.com", [password, "something-else"])
    assert cli.main(["create-user"]) == 1


def test_create_user_command_reports_invalid_data(migrated_database, monkeypatch, capsys, password):
    answer_prompts(monkeypatch, "viet@example.com", ["short", "short"])
    assert cli.main(["create-user"]) == 1
    assert "ít nhất" in capsys.readouterr().err


def test_grant_admin_command(make_user, db_session, monkeypatch, capsys):
    user = make_user("viet@example.com")
    make_user("other@example.com")
    monkeypatch.setattr("builtins.input", lambda prompt: " Viet@Example.com ")
    assert cli.main(["grant-admin"]) == 0
    assert "viet@example.com" in capsys.readouterr().out
    db_session.refresh(user)
    assert user.is_admin is True
    assert get_user_by_email(db_session, "other@example.com").is_admin is False


def test_grant_admin_command_reports_unknown_email(migrated_database, monkeypatch, capsys):
    monkeypatch.setattr("builtins.input", lambda prompt: "nobody@example.com")
    assert cli.main(["grant-admin"]) == 1
    assert "Không có tài khoản nào" in capsys.readouterr().err
