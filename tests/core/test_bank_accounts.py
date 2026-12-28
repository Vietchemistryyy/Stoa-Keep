import pytest
from cryptography.fernet import Fernet
from sqlmodel import text

from stoa_keep.core.bank_accounts import (
    InvalidBankAccountError,
    delete_bank_account,
    get_bank_account,
    save_bank_account,
)
from stoa_keep.core.config import get_settings


@pytest.fixture
def user(make_user):
    return make_user()


def test_saving_again_replaces_the_account(db_session, user):
    save_bank_account(db_session, user, "VCB", "0123 456.789", " Nguyễn  Đức Việt ")
    account = get_bank_account(db_session, user.id)
    assert (account.bank.name, account.account_number, account.holder_name) == (
        "Vietcombank",
        "0123456789",
        "NGUYEN DUC VIET",
    )
    save_bank_account(db_session, user, "MB", "VIETSG", "Viet")
    account = get_bank_account(db_session, user.id)
    assert (account.bank_code, account.account_number) == ("MB", "VIETSG")
    delete_bank_account(db_session, user)
    delete_bank_account(db_session, user)
    assert get_bank_account(db_session, user.id) is None


@pytest.mark.parametrize("account_number", ["", "123", "1" * 20, "12345٣", "1234<b>"])
def test_wrong_fields_are_all_reported_and_nothing_is_saved(db_session, user, account_number):
    with pytest.raises(InvalidBankAccountError) as problem:
        save_bank_account(db_session, user, "KHONGCO", account_number, "  ")
    assert problem.value.messages.keys() == {"bank_code", "account_number", "holder_name"}
    assert get_bank_account(db_session, user.id) is None


def test_account_is_encrypted_and_hidden_when_the_key_is_lost(db_session, user, monkeypatch):
    monkeypatch.setenv("STOA_MESSAGE_ENCRYPTION_KEY", Fernet.generate_key().decode())
    get_settings.cache_clear()
    save_bank_account(db_session, user, "VCB", "0123456789", "Viet")
    stored = db_session.exec(
        text("SELECT account_number, holder_name FROM user_bank_account")
    ).one()
    assert all(value.startswith("encrypted:v1:") for value in stored)
    monkeypatch.setenv("STOA_MESSAGE_ENCRYPTION_KEY", Fernet.generate_key().decode())
    get_settings.cache_clear()
    db_session.expire_all()
    assert get_bank_account(db_session, user.id) is None
