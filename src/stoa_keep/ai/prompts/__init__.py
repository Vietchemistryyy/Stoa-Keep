"""Prompt lưu thành file .md trong thư mục này, đọc bằng `load_prompt("<tên file>")`.

Biến trong prompt viết dạng `{ten_bien}` và được điền bằng `str.format`.
"""

from functools import cache
from pathlib import Path

PROMPTS_DIR = Path(__file__).parent


@cache
def _read_prompt_file(name: str) -> str:
    path = PROMPTS_DIR / f"{name}.md"
    if path.parent != PROMPTS_DIR or not path.is_file():
        raise FileNotFoundError(f"Không có prompt tên '{name}' trong {PROMPTS_DIR}")
    return path.read_text(encoding="utf-8")


def load_prompt(name: str, **variables: str) -> str:
    return _read_prompt_file(name).format(**variables)
