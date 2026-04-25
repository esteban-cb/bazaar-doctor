from __future__ import annotations

import logging
import sys

_LOGGER_NAME = "bazaar_doctor"
_VERBOSITY_DEBUG = 2
_VERBOSITY_INFO = 1


def configure_logging(verbosity: int = 0, *, quiet: bool = False) -> logging.Logger:
    """Configure the package logger.

    ``verbosity`` follows the standard ``-v / -vv`` convention. ``quiet`` overrides
    everything to log only errors. Logs are written to stderr to keep stdout clean
    for machine-readable output (json, ndjson, markdown).
    """

    if quiet:
        level = logging.ERROR
    elif verbosity >= _VERBOSITY_DEBUG:
        level = logging.DEBUG
    elif verbosity == _VERBOSITY_INFO:
        level = logging.INFO
    else:
        level = logging.WARNING

    logger = logging.getLogger(_LOGGER_NAME)
    logger.setLevel(level)
    if not logger.handlers:
        handler = logging.StreamHandler(stream=sys.stderr)
        handler.setFormatter(logging.Formatter("%(asctime)s %(levelname)s %(name)s %(message)s"))
        logger.addHandler(handler)
    logger.propagate = False
    return logger


def get_logger() -> logging.Logger:
    return logging.getLogger(_LOGGER_NAME)
