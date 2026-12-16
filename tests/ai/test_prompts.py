import pytest

from stoa_keep.ai import load_prompt


def test_load_prompt_fills_variables():
    prompt = load_prompt(
        "evening_reflection", entry_date="16/12/2026", journal_entry="Hôm nay đi bộ 5 km."
    )
    assert "16/12/2026" in prompt
    assert "Hôm nay đi bộ 5 km." in prompt


@pytest.mark.parametrize("name", ["khong_ton_tai", "../__init__"])
def test_load_prompt_rejects_unknown_or_outside_names(name):
    with pytest.raises(FileNotFoundError):
        load_prompt(name)
