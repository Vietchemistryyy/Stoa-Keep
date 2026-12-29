from urllib.parse import parse_qs, urlsplit

import pytest

from stoa_keep.core.banks import BANKS
from stoa_keep.core.money import Money
from stoa_keep.core.vietqr import BankTransfer, bank_app_links, vietqr_image, vietqr_text


def transfer(amount_minor: int, message: str) -> BankTransfer:
    return BankTransfer(BANKS["ACB"], "257678859", Money(amount_minor, "VND"), message)


@pytest.mark.parametrize(
    ("amount_minor", "message", "expected"),
    [
        (
            10_000,
            "Chuyen tien",
            "00020101021238530010A0000007270123000697041601092576788590208QRIBFTTA"
            "53037045405100005802VN62150811Chuyen tien630453E6",
        ),
        (
            1_000,
            "Chuyen tien",
            "00020101021238530010A0000007270123000697041601092576788590208QRIBFTTA"
            "5303704540410005802VN62150811Chuyen tien6304BBB8",
        ),
        (
            999_999,
            "Cam on nhe",
            "00020101021238530010A0000007270123000697041601092576788590208QRIBFTTA"
            "530370454069999995802VN62140810Cam on nhe6304E786",
        ),
    ],
)
def test_text_matches_published_vietqr_samples(amount_minor, message, expected):
    """Mẫu lấy từ tài liệu của thư viện vietnam-qr-pay, không phải do code này tạo ra."""
    assert vietqr_text(transfer(amount_minor, message)) == expected


def test_text_without_amount_matches_published_sample():
    """Mẫu cùng nguồn với trên, ở đó mã không có số tiền."""
    assert vietqr_text(BankTransfer(BANKS["ACB"], "257678859")) == (
        "00020101021138530010A0000007270123000697041601092576788590208QRIBFTTA53037045802VN6304AE9F"
    )


def test_image_can_be_saved_as_a_picture():
    assert vietqr_image(transfer(1_000, "x")).startswith("data:image/png;base64,")


def test_app_links_carry_the_transfer_but_not_the_holder_name():
    links = bank_app_links(transfer(45_000, "Viet tra tien"), "https://stoa.test/groups/1/debts/2")
    assert [parse_qs(urlsplit(link.url).query)["app"] for link in links] == [
        ["mb"],
        ["icb"],
        ["bidv"],
        ["acb"],
        ["ocb"],
    ]
    address = urlsplit(links[0].url)
    assert (address.scheme, address.netloc, address.path) == ("https", "dl.vietqr.io", "/pay")
    assert parse_qs(address.query) == {
        "app": ["mb"],
        "ba": ["257678859@acb"],
        "am": ["45000"],
        "tn": ["Viet tra tien"],
        "url": ["https://stoa.test/groups/1/debts/2"],
    }


def test_every_bank_has_its_own_six_digit_number():
    numbers = [bank.bin for bank in BANKS.values()]
    assert len(set(numbers)) == len(numbers)
    assert all(len(number) == 6 and number.isdigit() for number in numbers)
