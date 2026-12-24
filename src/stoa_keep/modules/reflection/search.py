"""Tìm trong các bài suy ngẫm cũ (REF-06), gõ không dấu cũng tìm được.

So từng chữ trong Python chứ không dùng tìm kiếm của database, lý do và số đo ở ADR-0023.
"""

import re
import unicodedata
from dataclasses import dataclass
from datetime import date

from sqlmodel import Session, col, select

from stoa_keep.core.people import without_accents
from stoa_keep.modules.reflection.models import ReflectionEntry


@dataclass(frozen=True)
class TextPart:
    text: str
    is_match: bool


@dataclass(frozen=True)
class Excerpt:
    """Một đoạn ngắn quanh chỗ khớp đầu tiên của một câu trả lời."""

    field: str
    parts: list[TextPart]


@dataclass(frozen=True)
class FoundEntry:
    day: date
    mood: int | None
    has_phrase: bool  # các chữ cần tìm đứng liền nhau, đúng thứ tự
    excerpts: list[Excerpt]


@dataclass(frozen=True)
class SearchResults:
    total: int
    entries: list[FoundEntry]


@dataclass(frozen=True, order=True)
class _Span:
    start: int
    end: int


def search_entries(session: Session, user_id: int, query: str, limit: int = 50) -> SearchResults:
    """Các bài có đủ mọi chữ trong `query`, bài có cả cụm liền nhau đứng trước, rồi tới bài mới hơn.

    Khớp nguyên chữ, vì "an" mà ra cả "làm", "bạn" thì kết quả nào cũng có. Chữ gõ có dấu chỉ khớp
    đúng dấu đó, chữ gõ không dấu khớp mọi dấu.
    """
    wanted = [_with_marks_last(word) for word in re.findall(r"\w+", _composed(query))]
    if not wanted:
        return SearchResults(total=0, entries=[])
    entries = session.exec(
        select(ReflectionEntry)
        .where(ReflectionEntry.user_id == user_id)
        .order_by(col(ReflectionEntry.entry_date).desc())
    )
    found = [match for entry in entries if (match := _match_entry(entry, wanted))]
    found.sort(key=lambda match: not match.has_phrase)  # sort giữ nguyên thứ tự ngày
    return SearchResults(total=len(found), entries=found[:limit])


def _composed(text: str) -> str:
    """Mỗi chữ cái có dấu là một ký tự, vì macOS và iOS có thể gửi dấu thành ký tự rời."""
    return unicodedata.normalize("NFC", text)


def _with_marks_last(word: str) -> str:
    """Chữ thường với dấu dồn về cuối, để hai cách đặt dấu "hòa" và "hoà" là một."""
    letters = unicodedata.normalize("NFD", word.lower())
    return "".join(sorted(letters, key=unicodedata.combining))


class _PlainLetters(dict[int, str]):
    """Bảng cho `str.translate`: mỗi chữ cái đổi thành đúng một chữ thường không dấu, nên vị trí
    trong bản không dấu cũng là vị trí trong bài gốc."""

    def __missing__(self, code: int) -> str:
        letter = without_accents(chr(code))
        self[code] = letter if len(letter) == 1 else chr(code)
        return self[code]


_plain_letters = _PlainLetters()


def _match_entry(entry: ReflectionEntry, wanted: list[str]) -> FoundEntry | None:
    texts = {
        "did_well": _composed(entry.did_well),
        "could_improve": _composed(entry.could_improve),
        "do_differently": _composed(entry.do_differently),
        "free_text": _composed(entry.free_text),
    }
    spans = {field: _find_phrase(text, wanted) for field, text in texts.items()}
    has_phrase = any(spans.values())
    if not has_phrase:
        for word in dict.fromkeys(wanted):
            word_spans = {field: _find_phrase(text, [word]) for field, text in texts.items()}
            if not any(word_spans.values()):
                return None
            spans = {field: spans[field] + word_spans[field] for field in texts}
    return FoundEntry(
        day=entry.entry_date,
        mood=entry.mood,
        has_phrase=has_phrase,
        excerpts=[
            Excerpt(field, _cut_around(texts[field], sorted(set(field_spans))))
            for field, field_spans in spans.items()
            if field_spans
        ],
    )


def _find_phrase(text: str, wanted: list[str]) -> list[_Span]:
    """Những chỗ các chữ `wanted` đứng liền nhau.

    Tìm trong bản không dấu trước cho nhanh, thấy rồi mới so dấu với bài gốc.
    """
    plain_text = text.translate(_plain_letters)
    pattern = re.compile(
        r"(?<!\w)" + r"\W+".join(re.escape(without_accents(word)) for word in wanted) + r"(?!\w)"
    )
    spans = []
    match = pattern.search(plain_text)
    while match:
        written = re.findall(r"\w+", text[match.start() : match.end()])
        is_match = all(
            word in (_with_marks_last(original), without_accents(original))
            for word, original in zip(wanted, written, strict=True)
        )
        if is_match:
            spans.append(_Span(match.start(), match.end()))
        match = pattern.search(plain_text, match.end() if is_match else match.start() + 1)
    return spans


def _cut_around(text: str, spans: list[_Span]) -> list[TextPart]:
    """Khoảng 240 ký tự quanh chỗ khớp đầu tiên, cắt ở khoảng trắng."""
    first = spans[0]
    start = max(0, first.start - 80)
    if start > 0:
        start = text.find(" ", start, first.start) + 1 or start
    end = max(first.end, start + 240)
    if end < len(text):
        last_space = text.rfind(" ", first.end, end)
        end = end if last_space == -1 else last_space

    parts = [TextPart("... ", is_match=False)] if start > 0 else []
    position = start
    for span in spans:
        if span.end > end:
            break
        parts.append(TextPart(text[position : span.start], is_match=False))
        parts.append(TextPart(text[span.start : span.end], is_match=True))
        position = span.end
    parts.append(TextPart(text[position:end], is_match=False))
    if end < len(text):
        parts.append(TextPart(" ...", is_match=False))
    return [part for part in parts if part.text]
