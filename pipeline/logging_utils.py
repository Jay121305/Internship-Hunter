"""Logging helpers with optional rich formatting."""

from __future__ import annotations

import logging


def configure_logging(verbose: bool = False) -> None:
    """Configure application logging once."""

    level = logging.DEBUG if verbose else logging.INFO
    try:
        from rich.logging import RichHandler  # type: ignore[import-not-found]

        logging.basicConfig(
            level=level,
            format="%(message)s",
            datefmt="[%X]",
            handlers=[RichHandler(rich_tracebacks=True, show_path=False)],
            force=True,
        )
    except ImportError:
        logging.basicConfig(level=level, format="%(levelname)s %(name)s: %(message)s", force=True)
