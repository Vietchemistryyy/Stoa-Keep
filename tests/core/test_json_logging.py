import json
import logging
import logging.config
import sys

import httpx2
import pytest
import uvicorn

from stoa_keep import cli
from stoa_keep.core.config import get_settings
from stoa_keep.core.json_logging import JsonFormatter, json_log_config


def test_log_line_is_json_with_message_and_traceback():
    try:
        raise ValueError("hỏng")
    except ValueError:
        record = logging.LogRecord(
            "stoa_keep", logging.ERROR, __file__, 1, "Lỗi ở %s", ("đây",), sys.exc_info()
        )
    line = JsonFormatter().format(record)
    event = json.loads(line)
    assert "\n" not in line
    assert event["message"] == "Lỗi ở đây"
    assert event["level"] == "ERROR"
    assert "ValueError: hỏng" in event["exception"]


@pytest.mark.parametrize(
    ("environment", "writes_json"), [("development", False), ("develop", True)]
)
def test_server_writes_json_logs_only_outside_development(monkeypatch, environment, writes_json):
    monkeypatch.setenv("STOA_ENV", environment)
    monkeypatch.setenv("STOA_SECRET_KEY", "khoa-chi-dung-trong-test")
    monkeypatch.setenv("STOA_ALLOWED_HOSTS", "stoa.example.com")
    get_settings.cache_clear()
    options = {}
    monkeypatch.setattr(uvicorn, "run", lambda app, **received: options.update(received))
    cli.run_server()
    formatters = options["log_config"]["formatters"].values()
    assert any(formatter["()"] is JsonFormatter for formatter in formatters) == writes_json


@pytest.fixture
def restored_logging():
    """Trả lại cấu hình của pytest sau khi test đổi cách ghi log của cả process."""
    root, library = logging.getLogger(), logging.getLogger("httpx2")
    access = logging.getLogger("uvicorn.access")
    handlers, level, library_level = root.handlers[:], root.level, library.level
    access_filters = access.filters[:]
    yield
    root.handlers[:] = handlers
    root.setLevel(level)
    library.setLevel(library_level)
    access.filters[:] = access_filters


def test_server_log_does_not_record_addresses_the_app_calls(restored_logging, capsys):
    logging.config.dictConfig(json_log_config())
    transport = httpx2.MockTransport(lambda request: httpx2.Response(201))
    with httpx2.Client(transport=transport) as client:
        client.post("https://fcm.googleapis.com/fcm/send/dia-chi-cua-thiet-bi")
    logging.getLogger("stoa_keep").info("Dòng log của app")
    output = capsys.readouterr().out
    assert "dia-chi-cua-thiet-bi" not in output
    assert "Dòng log của app" in output


def test_server_log_does_not_record_what_people_search_for(restored_logging, capsys):
    logging.config.dictConfig(json_log_config())
    logging.getLogger("uvicorn.access").info(
        '%s - "%s %s HTTP/%s" %d', "1.2.3.4:5", "GET", "/groups/1/search?words=bi-mat", "1.1", 200
    )
    output = capsys.readouterr().out
    assert "GET /groups/1/search HTTP/1.1" in output
    assert "bi-mat" not in output
