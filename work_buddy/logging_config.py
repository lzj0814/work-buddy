"""Structured logging for work-buddy agents and workflows.

Sets up per-session logging under agents/<session>/logs/ with both
file and console output. All work_buddy modules use the standard
Python logging module — this just configures handlers and formatters.

Log records pass through a secret-redacting filter before reaching a
handler so API keys, bearer tokens, and credentials embedded in URLs or
assignment text do not end up in log files or console output.

Usage:
    from work_buddy.logging_config import get_logger
    logger = get_logger(__name__)
    logger.info("Starting workflow", extra={"workflow": "analyze-contracts"})
"""

import logging
import re
import sys
import traceback
from datetime import datetime
from logging.handlers import RotatingFileHandler
from pathlib import Path

from work_buddy.agent_session import get_session_dir


_configured = False

REDACTED = "[REDACTED]"

# Ordered most-specific first. Each pattern replaces only the secret span so
# surrounding diagnostic context stays readable. Patterns deliberately require
# realistic token lengths so ordinary words ("token", "password") and short
# identifiers are left alone.
_SECRET_PATTERNS: tuple[tuple[re.Pattern[str], str], ...] = (
    # PEM private key blocks (headers are enough to make a log unsafe).
    (
        re.compile(
            r"-----BEGIN [A-Z0-9 ]*PRIVATE KEY-----.*?-----END [A-Z0-9 ]*PRIVATE KEY-----",
            re.DOTALL,
        ),
        REDACTED,
    ),
    # Credentials embedded in URLs: scheme://user:password@host
    (
        re.compile(r"([a-zA-Z][a-zA-Z0-9+.\-]*://[^/\s:@]+:)([^/\s@]+)(@)"),
        rf"\1{REDACTED}\3",
    ),
    # Authorization scheme tokens.
    (
        re.compile(r"(?i)\b(Bearer|Basic|Token)\s+[A-Za-z0-9._~+/=\-]{12,}"),
        rf"\1 {REDACTED}",
    ),
    # Well-known provider key prefixes.
    (
        re.compile(
            r"\b(?:sk-[A-Za-z0-9_\-]{16,}|sk-ant-[A-Za-z0-9_\-]{16,}"
            r"|pk-[A-Za-z0-9_\-]{16,}|rk-[A-Za-z0-9_\-]{16,}"
            r"|gh[pousr]_[A-Za-z0-9]{20,}|github_pat_[A-Za-z0-9_]{20,}"
            r"|glpat-[A-Za-z0-9_\-]{16,}|xox[abprs]-[A-Za-z0-9\-]{10,}"
            r"|AKIA[0-9A-Z]{16}|AIza[0-9A-Za-z_\-]{30,})"
        ),
        REDACTED,
    ),
    # JSON Web Tokens.
    (
        re.compile(r"\beyJ[A-Za-z0-9_\-]{8,}\.[A-Za-z0-9_\-]{8,}\.[A-Za-z0-9_\-]{8,}\b"),
        REDACTED,
    ),
    # Telegram bot tokens: <bot id>:<secret>
    (
        re.compile(r"\b\d{8,12}:[A-Za-z0-9_\-]{30,}\b"),
        REDACTED,
    ),
    # key=value / key: value assignments for sensitive names.
    (
        re.compile(
            r"(?i)\b(api[_-]?key|access[_-]?token|refresh[_-]?token|auth[_-]?token"
            r"|secret[_-]?key|client[_-]?secret|private[_-]?key|password|passwd|pwd"
            r"|authorization|cookie|set-cookie|token)(\s*[:=]\s*)"
            r"([\"']?)([^\s\"',;&]{6,})\3"
        ),
        rf"\1\2{REDACTED}",
    ),
)


def redact_secrets(text: str) -> str:
    """Return ``text`` with credentials and tokens replaced by ``[REDACTED]``."""
    if not text:
        return text
    for pattern, replacement in _SECRET_PATTERNS:
        text = pattern.sub(replacement, text)
    return text


class SecretRedactingFilter(logging.Filter):
    """Scrub secrets from rendered messages and exception text before output."""

    def filter(self, record: logging.LogRecord) -> bool:
        try:
            message = record.getMessage()
        except Exception:
            return True
        try:
            redacted = redact_secrets(message)
            if redacted != message:
                record.msg = redacted
                record.args = None
            if record.exc_info and record.exc_info[0] is not None:
                formatted = "".join(traceback.format_exception(*record.exc_info))
                record.exc_text = redact_secrets(formatted).rstrip("\n")
        except Exception:
            pass  # never drop a record because redaction failed
        return True


def _get_log_dir() -> Path:
    """Get the logs directory for the current session."""
    log_dir = get_session_dir() / "logs"
    log_dir.mkdir(exist_ok=True)
    return log_dir


def setup_logging(level: int = logging.INFO) -> None:
    """Configure logging for the current agent session.

    Sets up:
    - File handler: agents/<session>/logs/work_buddy.log (all levels)
    - Console handler: stderr (INFO and above)

    Safe to call multiple times — only configures once per process.
    """
    global _configured
    if _configured:
        return
    _configured = True

    from work_buddy.storage.read_only import process_read_only
    if process_read_only():
        logging.basicConfig(level=level, stream=sys.stderr)
        return

    # Force std streams to UTF-8 with backslashreplace so non-ASCII log
    # output (e.g. Obsidian task descriptions, vault content) never
    # raises UnicodeEncodeError on Windows where the default codec is
    # cp1252. Layer 1 (PYTHONUTF8=1 in sidecar child env) covers the
    # production path; this is the standalone-launch / test fallback.
    for stream in (sys.stdout, sys.stderr):
        if hasattr(stream, "reconfigure"):
            try:
                stream.reconfigure(encoding="utf-8", errors="backslashreplace")
            except (ValueError, OSError):
                pass

    log_dir = _get_log_dir()
    log_file = log_dir / "work_buddy.log"

    root_logger = logging.getLogger("work_buddy")
    root_logger.setLevel(level)

    # File handler: detailed, all levels.
    #
    # ``%(process)d`` is not decoration. Session directories are keyed on
    # ``session_id[:8]`` (agent_session.get_session_dir), and the sidecar's
    # synthetic id is ``sidecar-`` plus 8 random hex, so the truncation discards
    # exactly the discriminating part: every sidecar instance shares one
    # directory and one log file, and the same holds for the ``wbuddy-`` CLI and
    # tray session. Without the pid, lines from two concurrent writers are
    # indistinguishable, and a duplicate daemon shows up only as every
    # scheduled job appearing twice. With it, two writers are obvious at a
    # glance.
    file_formatter = logging.Formatter(
        "%(asctime)s | %(levelname)-8s | pid=%(process)-6d | %(name)s | %(message)s",
        datefmt="%Y-%m-%dT%H:%M:%S",
    )
    # RotatingFileHandler so long-lived sessions (e.g. the sidecar's
    # synthetic self-session) can't grow this file unboundedly. Cap at
    # 16 MiB × 4 rotations → 80 MB ceiling per session.
    file_handler = RotatingFileHandler(
        log_file,
        maxBytes=16 * 1024 * 1024,
        backupCount=4,
        encoding="utf-8",
    )
    file_handler.setLevel(logging.DEBUG)
    file_handler.setFormatter(file_formatter)
    root_logger.addHandler(file_handler)

    # Console handler — concise with timestamp, INFO+, stdout (not stderr)
    console_formatter = logging.Formatter(
        "%(asctime)s | %(levelname)-8s | %(message)s",
        datefmt="%H:%M:%S",
    )
    console_handler = logging.StreamHandler(sys.stdout)
    console_handler.setLevel(logging.INFO)
    console_handler.setFormatter(console_formatter)
    root_logger.addHandler(console_handler)

    # One filter per handler so the rendered message (not the raw record on the
    # way to other, non-work-buddy handlers) is what gets scrubbed.
    redactor = SecretRedactingFilter()
    file_handler.addFilter(redactor)
    console_handler.addFilter(redactor)


def get_logger(name: str) -> logging.Logger:
    """Get a logger for the given module name.

    Automatically sets up logging on first call.
    """
    setup_logging()
    return logging.getLogger(name)
