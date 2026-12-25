"""Log dạng JSON, mỗi dòng một sự kiện, để nơi host tìm và lọc được theo từng trường."""

import json
import logging
from datetime import UTC, datetime
from typing import Any


class AccessLogWithoutQuery(logging.Filter):
    """Bỏ phần sau dấu hỏi trong địa chỉ mà uvicorn ghi: ở đó có chữ người dùng gõ vào ô tìm và mã
    đăng nhập của Google."""

    def filter(self, record: logging.LogRecord) -> bool:
        if isinstance(record.args, tuple):
            record.args = tuple(
                value.partition("?")[0] if isinstance(value, str) else value
                for value in record.args
            )
        return True


class JsonFormatter(logging.Formatter):
    def format(self, record: logging.LogRecord) -> str:
        event = {
            "time": datetime.fromtimestamp(record.created, UTC).isoformat(),
            "level": record.levelname,
            "logger": record.name,
            "message": record.getMessage(),
        }
        if record.exc_info:
            event["exception"] = self.formatException(record.exc_info)
        return json.dumps(event, ensure_ascii=False)


def json_log_config() -> dict[str, Any]:
    """Cấu hình cho `logging.config.dictConfig`: mọi log ra cùng một dạng."""
    return {
        "version": 1,
        "disable_existing_loggers": False,
        "formatters": {"json": {"()": JsonFormatter}},
        "filters": {"without_query": {"()": AccessLogWithoutQuery}},
        "handlers": {
            "stdout": {
                "class": "logging.StreamHandler",
                "stream": "ext://sys.stdout",
                "formatter": "json",
            }
        },
        "root": {"handlers": ["stdout"], "level": "INFO"},
        # Ở mức INFO, httpx2 ghi địa chỉ đầy đủ của mọi lời gọi, gồm địa chỉ nhận thông báo của từng
        # thiết bị. Lời gọi bị lỗi thì code của app đã tự ghi, không kèm địa chỉ
        "loggers": {
            "httpx2": {"level": "WARNING"},
            "uvicorn.access": {"filters": ["without_query"]},
        },
    }
