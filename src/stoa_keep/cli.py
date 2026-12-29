"""Lệnh dòng lệnh `stoa-keep`.

- `uv run stoa-keep`: chạy web server.
- `uv run stoa-keep create-user`: tạo tài khoản. Mật khẩu được hỏi bằng `getpass` (không hiện
  khi gõ, không lưu vào lịch sử shell), không bao giờ nhận qua tham số dòng lệnh.
"""

import argparse
import getpass
import sys

from sqlmodel import Session


def run_server() -> None:
    import uvicorn
    from uvicorn.config import LOGGING_CONFIG

    from stoa_keep.core.config import get_settings
    from stoa_keep.core.json_logging import json_log_config

    settings = get_settings()
    uvicorn.run(
        "stoa_keep.main:app",
        host=settings.host,
        port=settings.port,
        reload=settings.debug,
        proxy_headers=True,
        server_header=False,  # không cho người ngoài biết app chạy bằng uvicorn
        forwarded_allow_ips=settings.forwarded_allow_ips,
        log_config=LOGGING_CONFIG if settings.is_local else json_log_config(),
    )


def create_user_command() -> int:
    from stoa_keep.core.db import get_engine
    from stoa_keep.core.users import UserError, create_user
    from stoa_keep.main import register_module_hooks

    register_module_hooks()
    email = input("Email: ").strip()
    password = getpass.getpass("Mật khẩu: ")
    if password != getpass.getpass("Nhập lại mật khẩu: "):
        print("Hai lần nhập mật khẩu không khớp.", file=sys.stderr)
        return 1
    with Session(get_engine()) as session:
        try:
            user = create_user(session, email, password)
        except UserError as error:
            print(f"Không tạo được user: {error}", file=sys.stderr)
            return 1
    print(f"Đã tạo user {user.email} (id {user.id}).")
    return 0


def grant_admin_command() -> int:
    from stoa_keep.core.db import get_engine
    from stoa_keep.core.users import UserError, grant_admin

    email = input("Email của tài khoản cần nâng thành admin: ")
    with Session(get_engine()) as session:
        try:
            user = grant_admin(session, email)
        except UserError as error:
            print(f"Không nâng được thành admin: {error}", file=sys.stderr)
            return 1
        print(f"Tài khoản {user.email} đã là admin.")
    return 0


def migrate_command() -> int:
    from alembic.config import Config

    from stoa_keep.core.db import get_engine
    from stoa_keep.core.schema_upgrade import is_schema_current, upgrade_schema
    from stoa_keep.core.stored_text import encrypt_stored_text
    from stoa_keep.modules import import_all_models
    from stoa_keep.modules.groups.stored_messages import encrypt_stored_messages

    config = Config("alembic.ini")
    # Vừa có bảng mới thì bản app trước còn đang nhận người dùng và có thể chưa giải mã được. Để tới
    # lần khởi động sau mới đổi dữ liệu cũ, không thì họ thấy và lưu lại chuỗi đã mã hóa (ADR-0050)
    may_encrypt_old_text = is_schema_current(config)
    if not upgrade_schema(config):
        print("Database mới hơn bản app này, giữ nguyên và chạy tiếp.")
    with Session(get_engine()) as session:
        if encrypted_count := encrypt_stored_messages(session):
            print(f"Đã mã hóa {encrypted_count} tin nhắn và ảnh cũ.")
        import_all_models()
        if may_encrypt_old_text and (encrypted_count := encrypt_stored_text(session)):
            print(f"Đã mã hóa {encrypted_count} ô dữ liệu cũ khác.")
    return 0


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(prog="stoa-keep", description="Stoa Keep")
    subcommands = parser.add_subparsers(dest="command")
    subcommands.add_parser("serve", help="chạy web server (mặc định)")
    subcommands.add_parser("create-user", help="tạo tài khoản, hỏi email và mật khẩu")
    subcommands.add_parser("grant-admin", help="nâng một tài khoản có sẵn thành admin, hỏi email")
    subcommands.add_parser("migrate", help="chạy migration và mã hóa dữ liệu cũ")
    args = parser.parse_args(argv)

    if args.command == "create-user":
        return create_user_command()
    if args.command == "grant-admin":
        return grant_admin_command()
    if args.command == "migrate":
        return migrate_command()
    run_server()
    return 0
