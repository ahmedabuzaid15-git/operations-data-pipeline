"""Structured logging setup.

The pipeline used to be five offices running the same job five different,
undocumented ways. A 3am on-call read of "what happened during this run"
needs one consistent log line shape (timestamp, stage, row counts, outcome)
across every stage, not five styles of print statement.
"""

from __future__ import annotations

import logging
import sys

LOG_FORMAT = "%(asctime)s %(levelname)-8s %(name)-12s %(message)s"
DATE_FORMAT = "%Y-%m-%dT%H:%M:%S"


def configure_logging(level: int = logging.INFO) -> None:
    """Configure root logging once, with a consistent structured format."""
    root = logging.getLogger()
    if root.handlers:
        return
    handler = logging.StreamHandler(sys.stdout)
    handler.setFormatter(logging.Formatter(LOG_FORMAT, datefmt=DATE_FORMAT))
    root.addHandler(handler)
    root.setLevel(level)


def get_logger(name: str) -> logging.Logger:
    """Return a module-scoped logger, e.g. get_logger(__name__)."""
    return logging.getLogger(name)
