import json
import logging
import logging.config
import sys

import pytest
import uvicorn

from stoa_keep import cli
from stoa_keep.core.config import get_settings
from stoa_keep.core.json_logging import JsonFormatter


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
