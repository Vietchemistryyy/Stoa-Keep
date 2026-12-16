"""Module AI dùng chung cho mọi tính năng.

Các module nghiệp vụ không gọi thẳng SDK của nhà cung cấp AI nào. Chúng chỉ làm việc với
interface `AIProvider`, lấy qua `get_ai_provider()`. Nhờ vậy:

- Đổi nhà cung cấp (hoặc model) chỉ là đổi biến `STOA_AI_*`, không sửa code nghiệp vụ.
- Test thay provider thật bằng provider giả, không tốn tiền và không cần mạng.
- Khi `STOA_AI_PROVIDER=disabled`, app vẫn chạy; tính năng AI báo lỗi rõ ràng.

Cấu trúc:
    types.py        kiểu dữ liệu chung (ChatMessage) và lỗi (AIError, AIDisabledError)
    providers/      interface AIProvider và các cài đặt cụ thể, mỗi nhà cung cấp một file
    factory.py      chọn provider theo cấu hình
    prompts/        prompt dạng file .md, tách khỏi code để dễ đọc và sửa
"""

from stoa_keep.ai.factory import get_ai_provider
from stoa_keep.ai.prompts import load_prompt
from stoa_keep.ai.providers.base import AIProvider
from stoa_keep.ai.types import AIDisabledError, AIError, ChatMessage

__all__ = [
    "AIDisabledError",
    "AIError",
    "AIProvider",
    "ChatMessage",
    "get_ai_provider",
    "load_prompt",
]
