"""Các tính năng nghiệp vụ, mỗi tính năng một package (xem docs/architecture.md)."""

import importlib
import pkgutil


def import_all_models() -> None:
    """Import `models.py` của mọi module để SQLModel.metadata biết đủ các bảng.

    Alembic (migrations/env.py) và test so sánh model với migration cần hàm này.
    """
    importlib.import_module("stoa_keep.core.users")
    importlib.import_module("stoa_keep.core.avatars")
    importlib.import_module("stoa_keep.core.bank_accounts")
    importlib.import_module("stoa_keep.core.sessions")
    importlib.import_module("stoa_keep.core.push")
    importlib.import_module("stoa_keep.core.login_attempts")
    importlib.import_module("stoa_keep.core.people_search_limit")
    importlib.import_module("stoa_keep.core.pending_signups")
    importlib.import_module("stoa_keep.core.site_settings")
    importlib.import_module("stoa_keep.core.scene_schedule")
    importlib.import_module("stoa_keep.core.administration")
    for module_info in pkgutil.iter_modules(__path__):
        if not module_info.ispkg:
            continue
        models_module = f"{__name__}.{module_info.name}.models"
        try:
            importlib.import_module(models_module)
        except ModuleNotFoundError as error:
            if error.name != models_module:
                raise
