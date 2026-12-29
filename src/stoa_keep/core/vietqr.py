"""Mã VietQR để chuyển khoản, và link mở app ngân hàng điền sẵn thông tin (ADR-0049).

App tự tạo mã nên không phải gửi số tài khoản cho dịch vụ tạo ảnh nào.
"""

import binascii
from dataclasses import dataclass
from urllib.parse import urlencode

import segno

from stoa_keep.core.banks import Bank
from stoa_keep.core.money import Money


@dataclass(frozen=True)
class BankTransfer:
    """Nơi nhận tiền, có thể kèm số tiền và nội dung. Không có số tiền thì người chuyển tự gõ.

    `message` là chữ không dấu, tối đa 25 ký tự theo chuẩn EMVCo.
    """

    bank: Bank
    account_number: str
    amount: Money | None = None
    message: str = ""


@dataclass(frozen=True)
class BankAppLink:
    name: str
    url: str


def _field(field_id: str, value: str) -> str:
    return f"{field_id}{len(value):02}{value}"


def vietqr_text(transfer: BankTransfer) -> str:
    """Nội dung của mã QR: các trường EMVCo nối nhau, 4 ký tự cuối là mã kiểm tra."""
    receiver = _field("00", transfer.bank.bin) + _field("01", transfer.account_number)
    content = (
        _field("00", "01")  # phiên bản
        # 12: mã cho một lần chuyển, có sẵn số tiền. 11: mã dùng nhiều lần
        + _field("01", "12" if transfer.amount else "11")
        # NAPAS, chuyển tới tài khoản
        + _field("38", _field("00", "A000000727") + _field("01", receiver) + "0208QRIBFTTA")
        + _field("53", "704")  # đồng Việt Nam
        + (_field("54", str(transfer.amount.amount_minor)) if transfer.amount else "")
        + _field("58", "VN")
        + (_field("62", _field("08", transfer.message)) if transfer.message else "")
        + "6304"  # mã kiểm tra tính trên cả phần đầu của chính nó
    )
    return f"{content}{binascii.crc_hqx(content.encode('ascii'), 0xFFFF):04X}"


def vietqr_image(transfer: BankTransfer) -> str:
    """Ảnh PNG dạng `data:`, để lưu về máy được mà không cần thêm đường dẫn nào."""
    return segno.make_qr(vietqr_text(transfer), error="m").png_data_uri(scale=10)


def bank_app_links(transfer: BankTransfer, return_url: str) -> list[BankAppLink]:
    """Các app tự điền được theo https://www.vietqr.io/deeplink/bank-apps, xem ngày 28/12/2026.

    Bấm vào thì VietQR nhận số tài khoản, số tiền và nội dung. Tên chủ tài khoản không gửi, vì app
    ngân hàng tự tra từ số tài khoản.
    """
    query = urlencode(
        {"ba": f"{transfer.account_number}@{transfer.bank.code.lower()}"}
        | ({"am": str(transfer.amount.amount_minor)} if transfer.amount else {})
        | {"tn": transfer.message, "url": return_url}
    )
    return [
        BankAppLink(name, f"https://dl.vietqr.io/pay?app={app}&{query}")
        for app, name in [
            ("mb", "MB Bank"),
            ("icb", "VietinBank"),
            ("bidv", "BIDV"),
            ("acb", "ACB"),
            ("ocb", "OCB"),
        ]
    ]
