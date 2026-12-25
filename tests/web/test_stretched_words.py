"""Chữ có dấu gõ kéo dài trong ô chat. Phần tính toán ở `stretched-words.js` nên chạy bằng Node.

Cặp chữ hiện ra và chữ bị trả lại lấy từ bộ gõ thật: UniKey trả lại khi gõ dấu cách, Bamboo trả lại
ngay khi gõ thêm một chữ.
"""

import json
import shutil
import subprocess
from pathlib import Path

import pytest

import stoa_keep

NODE = shutil.which("node")


def restore(shown: str, typed: str) -> str | None:
    script = Path(stoa_keep.__file__).parent / "web/static/stretched-words.js"
    program = (
        "globalThis.htmx = { onLoad() {} };"
        f"{script.read_text(encoding='utf-8')}\n"
        f"const restored = restoreStretchedWord({json.dumps(shown)}, {json.dumps(typed)});"
        "console.log(JSON.stringify(restored));"
    )
    result = subprocess.run(  # noqa: S603 - báo sai: lệnh chỉ gồm file trong repo và chữ mẫu của test
        [NODE or "node", "-e", program], capture_output=True, check=True, encoding="utf-8"
    )
    return json.loads(result.stdout)


@pytest.mark.skipif(NODE is None, reason="Máy chưa cài Node; CI luôn có")
@pytest.mark.parametrize(
    ("shown", "typed", "expected"),
    [
        ("ơiiiii", "oiwiiii", "ơiiiii"),
        ("ơi", "oiwiiii", "ơiiiii"),
        ("ƠIIII", "OIWIII", "ƠIIII"),
        ("trời", "trowifiii", "trờiiii"),
        ("quáaa", "quasaaa", "quáaaa"),
        ("quấ", "quasaaa", "quáaaa"),
        ("cóoo", "coosooo", "cốooo"),
        ("đẹp", "ddejppp", "đẹppp"),
        ("đượccc", "dduwocjccc", "đượcccc"),
        ("nhưnggg", "nhwngggg", "nhưngggg"),
        ("ơiiii", "oi7iii", "ơiiii"),
        ("khôngggg", "kho6ngggg", "khôngggg"),
    ],
)
def test_stretched_word_gets_its_accents_back(shown, typed, expected):
    assert restore(shown, typed) == expected


@pytest.mark.skipif(NODE is None, reason="Máy chưa cài Node; CI luôn có")
@pytest.mark.parametrize(
    ("shown", "typed"),
    [
        ("sô", "soooo"),
        ("ưaaa", "waaa"),
        ("ưell", "well"),
        ("hâii", "hawaii"),
        ("Bảnett", "Barnett"),
        ("chế", "cheese"),
        ("ơi", "taxiiii"),
        ("ơi", "ơiiii"),
    ],
)
def test_other_words_stay_as_typed(shown, typed):
    assert restore(shown, typed) is None


def test_chat_page_loads_the_script_before_messages_are_sent(logged_in_client):
    page = logged_in_client.get("/groups").text
    assert page.index("stretched-words.js") < page.index("group-chat.js")
    assert logged_in_client.get("/static/stretched-words.js").status_code == 200
