"""Lấy thẻ xem trước cho tin vừa gửi, sau khi người gửi đã nhận trả lời.

Dùng luồng riêng thay vì BackgroundTasks: việc này chờ trang ngoài tới cả chục giây, còn
BackgroundTasks giữ lượt dùng database của request cho tới khi xong.
"""

import logging
from concurrent.futures import ThreadPoolExecutor

from sqlmodel import Session

from stoa_keep.core.db import get_engine
from stoa_keep.modules.groups import service
from stoa_keep.modules.groups.link_previews import fetch_page_preview
from stoa_keep.modules.groups.links import first_link
from stoa_keep.modules.groups.models import GroupMessage

logger = logging.getLogger(__name__)

# Hai trang cùng lúc là đủ, và trang chậm không chiếm luồng của request
_workers = ThreadPoolExecutor(max_workers=2, thread_name_prefix="link-preview")


def add_link_preview(user_id: int, group_id: int, message_id: int, url: str) -> None:
    preview = fetch_page_preview(url)
    if preview is None:
        return
    with Session(get_engine()) as session:
        try:
            service.save_link_preview(session, user_id, group_id, message_id, url, preview)
        except service.GroupError:
            logger.info("Bỏ thẻ xem trước vì tin đã bị xóa hoặc người gửi đã rời nhóm")


def _add_link_preview_or_log(user_id: int, group_id: int, message_id: int, url: str) -> None:
    """Lỗi trong luồng riêng không ai thấy, nên phải ghi lại. Chỉ ghi loại lỗi: lỗi có thể chép
    lại nội dung trang hoặc link."""
    try:
        add_link_preview(user_id, group_id, message_id, url)
    except Exception as error:
        logger.error("Không tạo được thẻ xem trước: %s", type(error).__name__)


def queue_link_preview(message: GroupMessage) -> None:
    """Chỉ link đầu tiên của tin có thẻ xem trước."""
    if link := first_link(message.body):
        _workers.submit(
            _add_link_preview_or_log, message.user_id, message.group_id, message.id, link.url
        )
