"""Chạy `service-worker.js` bằng Node, giả lập phần của trình duyệt."""

import json
import shutil
import subprocess
from pathlib import Path

import pytest

import stoa_keep

NODE = shutil.which("node")


@pytest.mark.skipif(NODE is None, reason="Máy chưa cài Node; CI luôn có")
def test_message_notification_stays_until_the_user_acts():
    script = Path(stoa_keep.__file__).parent / "web/static/service-worker.js"
    program = f"""
const listeners = {{}};
globalThis.self = {{
  addEventListener: (name, listener) => {{ listeners[name] = listener; }},
  clients: {{ matchAll: async () => [] }},
  registration: {{
    showNotification: async (title, options) =>
      console.log(JSON.stringify({{ title, ...options }})),
  }},
}};
{script.read_text(encoding="utf-8")}
const message = {{ key: "group-1", title: "Lan", body: "Có tin mới", path: "/groups/1" }};
listeners.push({{ data: {{ json: () => message }}, waitUntil: () => {{}} }});
"""
    result = subprocess.run(  # noqa: S603 - báo sai: lệnh chỉ gồm file trong repo và chữ mẫu của test
        [NODE or "node", "-e", program], capture_output=True, check=True, encoding="utf-8"
    )
    notification = json.loads(result.stdout)
    assert notification["title"] == "Lan"
    assert notification["requireInteraction"] is True
