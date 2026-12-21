"""Stoa Keep: nơi cất giữ một ngày của bạn."""

__version__ = "0.1.0"


def main() -> None:
    """Điểm vào của lệnh `uv run stoa-keep` (xem `stoa_keep.cli`)."""
    import sys

    from stoa_keep.cli import main as cli_main

    sys.exit(cli_main())
