import unicodedata
from datetime import date, timedelta

import pytest

from stoa_keep.core.users import User
from stoa_keep.modules.reflection.models import ReflectionEntry
from stoa_keep.modules.reflection.search import search_entries

TUESDAY = date(2026, 12, 22)


@pytest.fixture
def user(make_user):
    return make_user()


@pytest.fixture
def write(db_session):
    def _write(owner: User, day: date = TUESDAY, **content: str | int) -> None:
        db_session.add(ReflectionEntry(user_id=owner.id, entry_date=day, **content))
        db_session.commit()

    return _write


def matched_texts(results) -> list[str]:
    return [
        part.text
        for entry in results.entries
        for excerpt in entry.excerpts
        for part in excerpt.parts
        if part.is_match
    ]


@pytest.mark.parametrize(
    ("query", "matches"),
    [
        ("tam trang", ["Tâm trạng"]),
        ("TÂM TRẠNG", ["Tâm trạng"]),
        ("di dao", ["đi dạo"]),
        ("đi dao", ["đi dạo"]),
        ("hoà", ["hòa"]),  # hai cách đặt dấu thanh
        (unicodedata.normalize("NFD", "tâm trạng"), ["Tâm trạng"]),
        ("30/4", ["30/4"]),
        ("trang tam", ["Tâm", "trạng"]),  # đủ chữ nhưng không liền nhau theo thứ tự này
        ("tám trang", []),  # gõ có dấu thì phải đúng dấu
        ("rang", []),  # khớp nguyên chữ
        ("tam trang buon", []),  # thiếu một chữ
        (" ?! ", []),
        ("", []),
    ],
)
def test_search_matches_whole_words_with_or_without_accents(
    db_session, user, write, query, matches
):
    write(user, free_text="Tâm trạng khá hơn sau khi đi dạo ngày 30/4, thấy hòa thuận.")
    results = search_entries(db_session, user.id, query)
    assert matched_texts(results) == matches
    assert results.total == bool(matches)


def test_accented_word_is_found_right_after_the_same_letters_with_other_accents(
    db_session, user, write
):
    write(user, free_text="mà má mạ")
    assert matched_texts(search_entries(db_session, user.id, "má mạ")) == ["má mạ"]


def test_words_may_be_in_different_answers_of_one_entry(db_session, user, write):
    write(user, did_well="Gọi cho mẹ", do_differently="Dậy sớm")
    [entry] = search_entries(db_session, user.id, "me som").entries
    assert [excerpt.field for excerpt in entry.excerpts] == ["did_well", "do_differently"]


def test_entries_with_the_whole_phrase_come_first_then_newer_ones(db_session, user, write):
    write(user, TUESDAY, free_text="khách đến, rồi hàng xóm sang")
    write(user, TUESDAY - timedelta(days=2), free_text="gặp khách hàng")
    write(user, TUESDAY - timedelta(days=1), free_text="họp khách hàng")
    results = search_entries(db_session, user.id, "khach hang")
    assert [entry.day.day for entry in results.entries] == [21, 20, 22]


def test_search_never_returns_entries_of_other_users(db_session, user, write, make_user):
    write(make_user("other@example.com"), free_text="bí mật")
    assert search_entries(db_session, user.id, "bi mat").total == 0


def test_long_answer_is_cut_around_the_match(db_session, user, write):
    write(user, free_text="đầu " * 100 + "tâm trạng" + " cuối" * 100)
    [entry] = search_entries(db_session, user.id, "tam trang").entries
    shown = "".join(part.text for part in entry.excerpts[0].parts)
    assert len(shown) < 260
    assert shown.startswith("... đầu")
    assert " tâm trạng cuối" in shown
    assert shown.endswith("cuối ...")


def test_total_counts_entries_beyond_the_limit(db_session, user, write):
    for days in range(3):
        write(user, TUESDAY - timedelta(days=days), free_text="đọc sách")
    results = search_entries(db_session, user.id, "doc sach", limit=2)
    assert (results.total, len(results.entries)) == (3, 2)


def test_search_page_highlights_escaped_text_and_links_to_the_entry(logged_in_client, write):
    write(logged_in_client.user, free_text="<b>tâm trạng</b> tốt", mood=4)
    page = logged_in_client.post("/reflection/search", data={"query": "tam trang"}).text
    assert '1 bài có "tam trang"' in page
    assert "&lt;b&gt;<mark>tâm trạng</mark>&lt;/b&gt; tốt" in page
    assert f'href="/reflection/{TUESDAY}"' in page


def test_search_page_says_when_nothing_is_found(logged_in_client):
    assert "Không có bài nào" not in logged_in_client.get("/reflection/search").text
    page = logged_in_client.post("/reflection/search", data={"query": "tam trang"}).text
    assert 'Không có bài nào có "tam trang"' in page


def test_words_to_search_never_travel_in_the_url(logged_in_client, write):
    """Log của máy chủ ghi cả đường dẫn, còn chữ cần tìm là chuyện riêng (NFR-05)."""
    write(logged_in_client.user, free_text="tâm trạng")
    page = logged_in_client.get("/reflection/search?query=tam+trang").text
    assert "<mark>" not in page
    assert 'method="post" action="/reflection/search"' in page


def test_search_requires_login(client):
    assert client.get("/reflection/search", follow_redirects=False).status_code == 303


@pytest.mark.parametrize("path", ["/reflection", "/reflection/calendar"])
def test_reflection_pages_link_to_search(logged_in_client, path):
    assert 'href="/reflection/search"' in logged_in_client.get(path).text
