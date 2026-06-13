# ----------------------------------------------------------------------------
# Lightweight logging for diagnostics.
#
# The interactive console redraws itself every few seconds, so stdout is a poor
# place to read diagnostics. Everything is written to ./DARconfig/logs.log
# instead — tail that file to see what the responder is doing.
# ----------------------------------------------------------------------------

import logging
import os

_LOG_DIR = "./DARconfig"
_LOG_FILE = os.path.join(_LOG_DIR, "logs.log")


def get_logger(name: str = "dar") -> logging.Logger:
    logger = logging.getLogger(name)
    if logger.handlers:  # Already configured — reuse it.
        return logger

    logger.setLevel(logging.DEBUG)
    logger.propagate = False

    os.makedirs(_LOG_DIR, exist_ok=True)
    formatter = logging.Formatter(
        "%(asctime)s [%(levelname)s] %(message)s", "%Y-%m-%d %H:%M:%S"
    )

    file_handler = logging.FileHandler(_LOG_FILE, encoding="utf-8")
    file_handler.setLevel(logging.DEBUG)
    file_handler.setFormatter(formatter)
    logger.addHandler(file_handler)

    return logger
