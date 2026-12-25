"""Máy chủ tải trang do người dùng đưa địa chỉ mà không để lộ mạng nội bộ (ADR-0037)."""

import logging
import socket

import httpx2
import pytest

from stoa_keep.core.public_web import PublicWebError, fetch_public_page


@pytest.fixture
def addresses(monkeypatch) -> dict[str, str]:
    """IP của từng tên miền trong test; không hỏi DNS thật."""
    known = {"trang.vn": "93.184.215.14"}

    def look_up(host, *_):
        if host not in known:
            raise socket.gaierror
        return [(socket.AF_INET, socket.SOCK_STREAM, 6, "", (known[host], 0))]

    monkeypatch.setattr(socket, "getaddrinfo", look_up)
    return known


def fetch(url, answer, max_bytes=1000):
    return fetch_public_page(url, max_bytes, transport=httpx2.MockTransport(answer))


def test_connects_to_the_checked_ip_but_keeps_the_domain_for_https(addresses):
    def answer(request):
        assert request.url.host == "93.184.215.14"
        assert request.headers["Host"] == "trang.vn"
        assert request.extensions["sni_hostname"] == "trang.vn"
        return httpx2.Response(200, html="<p>Chào</p>")

    page = fetch("https://trang.vn/bai?so=1", answer)
    assert (page.url, page.is_ok, page.media_type) == (
        "https://trang.vn/bai?so=1",
        True,
        "text/html",
    )
    assert page.content.decode(page.charset) == "<p>Chào</p>"


@pytest.mark.parametrize(
    "ip",
    [
        "127.0.0.1",
        "10.0.0.5",
        "172.16.0.1",
        "192.168.1.1",
        "169.254.169.254",
        "100.64.0.1",
        "0.1.2.3",
        "224.0.0.1",
    ],
)
def test_never_connects_to_an_internal_address(addresses, ip):
    addresses["noi-bo.vn"] = ip

    def answer(request):
        if request.headers["Host"] == "trang.vn":
            return httpx2.Response(302, headers={"Location": "http://noi-bo.vn/"})
        pytest.fail("Đã nối tới địa chỉ nội bộ")

    for url in ("http://noi-bo.vn/", "https://trang.vn/chuyen-huong"):
        with pytest.raises(PublicWebError, match="không phải trang công khai"):
            fetch(url, answer)


@pytest.mark.parametrize(
    "url",
    ["http://trang.vn:5432/", "ftp://trang.vn/", "file:///etc/passwd", "https://a:b@trang.vn"],
)
def test_refuses_other_ports_schemes_and_embedded_passwords(addresses, url):
    with pytest.raises(PublicWebError):
        fetch(url, lambda request: pytest.fail("Không được gọi"))


def test_follows_relative_redirects_but_not_forever(addresses):
    def answer(request):
        if request.url.path == "/ngan":
            return httpx2.Response(301, headers={"Location": "/dai"})
        if request.url.path == "/vong":
            return httpx2.Response(301, headers={"Location": "/vong"})
        return httpx2.Response(200, text="tới nơi")

    assert fetch("https://trang.vn/ngan", answer).url == "https://trang.vn/dai"
    with pytest.raises(PublicWebError, match="quá nhiều lần"):
        fetch("https://trang.vn/vong", answer)


def test_long_page_is_cut_and_compressed_page_is_refused(addresses):
    page = fetch("https://trang.vn", lambda request: httpx2.Response(200, content=b"x" * 5000))
    assert (len(page.content), page.is_complete) == (1000, False)
    with pytest.raises(PublicWebError, match="nén"):
        fetch(
            "https://trang.vn",
            lambda request: httpx2.Response(
                200, headers={"Content-Encoding": "br"}, stream=httpx2.ByteStream(b"x")
            ),
        )


def test_failure_does_not_reveal_the_address(addresses, caplog):
    def answer(request):
        raise httpx2.ConnectError("không nối được tới trang.vn/bi-mat", request=request)

    with caplog.at_level(logging.INFO), pytest.raises(PublicWebError) as failure:
        fetch("https://trang.vn/bi-mat", answer)
    assert "bi-mat" not in str(failure.value)
    fetch("https://trang.vn/bi-mat", lambda request: httpx2.Response(200))
    assert "bi-mat" not in caplog.text
    with pytest.raises(PublicWebError, match="Không tìm thấy"):
        fetch("https://khong-co.vn", answer)
