from stoa_keep.core.bank_accounts import get_bank_account

ACCOUNT = {"bank_code": "TCB", "account_number": "19012345678", "holder_name": "Quốc Việt"}


def test_account_is_saved_shown_and_removed(logged_in_client, db_session):
    assert "Xóa tài khoản này" not in logged_in_client.get("/profile").text
    page = logged_in_client.post("/profile/bank-account", data=ACCOUNT).text
    assert '<option value="TCB" selected>' in page
    assert 'value="19012345678"' in page and 'value="QUOC VIET"' in page
    page = logged_in_client.post("/profile/bank-account/delete").text
    assert "19012345678" not in page
    assert get_bank_account(db_session, logged_in_client.user.id) is None


def test_wrong_account_is_explained_and_kept_in_the_form(logged_in_client):
    wrong = ACCOUNT | {"account_number": '12"<b>'}
    response = logged_in_client.post("/profile/bank-account", data=wrong)
    assert response.status_code == 400
    assert "Số tài khoản gồm 4 đến 19" in response.text
    assert "12&#34;&lt;b&gt;" in response.text and '<option value="TCB" selected>' in response.text
