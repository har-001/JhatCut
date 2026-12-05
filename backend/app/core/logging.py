"""Structured application logging with automatic secret redaction."""

import logging
import re
import sys

REDACTION_PATTERNS = [
    re.compile(r"(Bearer\s+)[A-Za-z0-9\-._~+/]+=*", re.IGNORECASE),
    re.compile(r"(token|password|secret|api_key|authorization)=([^&\s]+)", re.IGNORECASE),
]


class SecretRedactingFilter(logging.Filter):
    """Mask bearer tokens and sensitive query/kv parameters in log messages."""

    def filter(self, record: logging.LogRecord) -> bool:
        msg = str(record.getMessage())
        for pattern in REDACTION_PATTERNS:
            msg = pattern.sub(lambda m: f"{m.group(1)}[REDACTED]", msg)
        record.msg = msg
        record.args = ()
        return True


def configure_logging(level: int = logging.INFO) -> logging.Logger:
    """Configure structured logging on root application logger."""
    logger = logging.getLogger("clipforge")
    if not logger.handlers:
        handler = logging.StreamHandler(sys.stdout)
        formatter = logging.Formatter(
            "%(asctime)s | %(levelname)s | %(name)s | %(message)s"
        )
        handler.setFormatter(formatter)
        handler.addFilter(SecretRedactingFilter())
        logger.addHandler(handler)
    logger.setLevel(level)
    return logger
