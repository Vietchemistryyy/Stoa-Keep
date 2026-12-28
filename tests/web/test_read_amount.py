"""Tờ hóa đơn vẽ sẵn trong lúc gõ phải hiểu số tiền giống máy chủ lúc lưu.

Chạy `read-amount.js` bằng Node.
"""

import json
import shutil
import subprocess
from itertools import product
from pathlib import Path

import pytest

import stoa_keep
from stoa_keep.core.money import InvalidAmountError, parse_amount_minor

NODE = shutil.which("node")


def read_in_browser(texts: list[str]) -> list[int | None]:
    script = Path(stoa_keep.__file__).parent / "web/static/read-amount.js"
    program = (
        f"{script.read_text(encoding='utf-8')}\n"
        f"console.log(JSON.stringify({json.dumps(texts)}.map((text) => readAmount(text) || null)));"
    )
    result = subprocess.run(  # noqa: S603 - báo sai: lệnh chỉ gồm file trong repo và chữ mẫu của test
        [NODE or "node", "-e", program], capture_output=True, check=True, encoding="utf-8"
    )
    return json.loads(result.stdout)


def read_on_server(text: str) -> int | None:
    try:
        return parse_amount_minor(text, "VND")
    except InvalidAmountError:
        return None


@pytest.mark.skipif(NODE is None, reason="Máy chưa cài Node; CI luôn có")
def test_preview_reads_every_way_of_typing_like_the_server():
    numbers = ["0", "0,5", "0.500", "4", "4,5", "4.50", "4.500", "4,500", "45.000", "4500.500"]
    numbers += ["1.234.567", "4.500,5", "4,500.25", "1.2.3", "4.5000", "2.000.000", "", "4.", "-4"]
    units = ["", "k", " K", " nghìn", "ngan", "tr", " triệu", "trie\u0323\u0302u", " tỷ", "tỉ", "m"]
    tails = ["", "đ", " VNĐ", " đồng", "$", "2", "05", "250", "2500", " rưỡi", "200k", " 200 nghìn"]
    tails += ["1tr", "300 triệu 50k", "200k5", "k"]
    texts = ["".join(pieces) for pieces in product(numbers, units, tails)]
    in_browser = dict(zip(texts, read_in_browser(texts), strict=True))
    assert in_browser == {text: read_on_server(text) for text in texts}
    assert in_browser["4.500k"] == 4_500_000


def test_every_page_loads_the_reader_before_the_bill_form(logged_in_client):
    page = logged_in_client.get("/").text
    assert page.index("read-amount.js") < page.index("group-bills.js")
    assert logged_in_client.get("/static/read-amount.js").status_code == 200
