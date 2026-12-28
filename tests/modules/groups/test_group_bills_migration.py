"""Migration 0043 giữ nguyên khoản đã ghi và số nợ, cả khi nâng cấp lẫn khi lùi lại."""

from alembic import command
from sqlalchemy import text

from stoa_keep.core.db import get_engine
from stoa_keep.modules.groups import debts, service


def test_existing_expenses_keep_their_debts(
    alembic_config, migrated_database, db_session, make_user
):
    viet, lan, minh = (make_user(f"{name}@example.com") for name in ("viet", "lan", "minh"))
    user_ids = [viet.id, lan.id, minh.id]
    group_id = service.create_group(db_session, viet.id, "Nhà mình").id
    service.add_members(db_session, viet.id, group_id, user_ids[1:], None)
    db_session.close()
    command.downgrade(alembic_config, "0042")
    # Việt trả 300.000 và Lan trả 90.000, đều chia ba: Minh còn trả Việt 130.000, Lan trả 40.000
    with get_engine().begin() as connection:
        for payer_id, amount in [(user_ids[0], 300_000), (user_ids[1], 90_000)]:
            expense_id = connection.execute(
                text(
                    "INSERT INTO group_expense (user_id, group_id, amount_minor, currency,"
                    " description, spent_on, is_settlement) VALUES (:payer_id, :group_id, :amount,"
                    " 'VND', 'Ăn lẩu', '2026-12-20', false) RETURNING id"
                ),
                {"payer_id": payer_id, "group_id": group_id, "amount": amount},
            ).scalar_one()
            for user_id in user_ids:
                connection.execute(
                    text(
                        "INSERT INTO group_expense_share (user_id, expense_id, amount_minor)"
                        " VALUES (:user_id, :expense_id, :amount)"
                    ),
                    {"user_id": user_id, "expense_id": expense_id, "amount": amount // 3},
                )
    command.upgrade(alembic_config, "head")
    assert {
        debt.user_id: debt.to_pay.amount_minor
        for debt in debts.list_debts(db_session, user_ids[0], group_id)
    } == {user_ids[1]: -40_000, user_ids[2]: -130_000}
    db_session.close()

    command.downgrade(alembic_config, "0042")
    try:
        with get_engine().connect() as connection:
            kept = connection.execute(text("SELECT count(*) FROM group_expense_share")).scalar_one()
        assert kept == 6
    finally:
        command.upgrade(alembic_config, "head")
