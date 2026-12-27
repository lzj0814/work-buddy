"""Encoding-safety tests for setup_logging().

Ensures sys.stdout / sys.stderr get reconfigured so non-ASCII log
output never crashes regardless of the surrounding console codec.
"""

import io
import logging
import sys

import pytest

from work_buddy import logging_config


@pytest.fixture(autouse=True)
def _reset_logging_config():
    logging_config._configured = False
    yield
    logging_config._configured = False
    logging.getLogger("work_buddy").handlers.clear()


def _cp1252_stream() -> io.TextIOWrapper:
    """Mimic a Windows-default child-process stdout - the precondition
    that triggers the cp1252 UnicodeEncodeError class of bug."""
    return io.TextIOWrapper(io.BytesIO(), encoding="cp1252", write_through=True)


def test_setup_reconfigures_stdout_to_utf8_backslashreplace(monkeypatch):
    monkeypatch.setattr(sys, "stdout", _cp1252_stream())
    logging_config.setup_logging()
    assert sys.stdout.encoding.lower() == "utf-8"
    assert sys.stdout.errors == "backslashreplace"


def test_setup_reconfigures_stderr_to_utf8_backslashreplace(monkeypatch):
    monkeypatch.setattr(sys, "stderr", _cp1252_stream())
    logging_config.setup_logging()
    assert sys.stderr.encoding.lower() == "utf-8"
    assert sys.stderr.errors == "backslashreplace"


def test_setup_handles_unreconfigurable_stream(monkeypatch):
    """Streams without .reconfigure (test harnesses, exotic captures)
    must not break setup."""
    class _NoReconfigure:
        encoding = "cp1252"
        def write(self, s):
            return len(s)
        def flush(self):
            pass
    monkeypatch.setattr(sys, "stdout", _NoReconfigure())
    logging_config.setup_logging()  # must not raise


def test_setup_is_idempotent(monkeypatch):
    monkeypatch.setattr(sys, "stdout", _cp1252_stream())
    logging_config.setup_logging()
    logging_config.setup_logging()  # must not raise


def test_log_with_non_ascii_under_cp1252_does_not_crash(monkeypatch, tmp_path):
    """Class-level regression test. Install a cp1252 sys.stdout, run
    setup_logging, emit non-ASCII through the logger. Without the
    reconfigure block this would raise UnicodeEncodeError."""
    monkeypatch.setattr(logging_config, "_get_log_dir", lambda: tmp_path)
    fake_stdout = _cp1252_stream()
    monkeypatch.setattr(sys, "stdout", fake_stdout)

    # Logger name must be under "work_buddy.*" so it inherits the handlers
    # setup_logging attaches to that logger. A bare "test.encoding" wouldn't.
    log = logging_config.get_logger("work_buddy.test.encoding")
    log.info("smoke - arrow %s em-dash %s", "→", "—")

    for h in logging.getLogger("work_buddy").handlers:
        h.flush()
    fake_stdout.flush()

    raw = fake_stdout.buffer.getvalue()
    assert raw, "no bytes written - handler chain may be broken"
    raw.decode("utf-8")  # raises if not valid utf-8


# ---------------------------------------------------------------------------
# Secret redaction
# ---------------------------------------------------------------------------

from work_buddy.logging_config import redact_secrets  # noqa: E402


@pytest.mark.parametrize("raw,secret", [
    ("authorization: Bearer eyJhbGciOiJIUzI1NiJ9.eyJzdWIiOiIxMjM0NTY3ODkwIn0.abcdefghijklmnop",
     "eyJhbGciOiJIUzI1NiJ9"),
    ("OPENAI_API_KEY=sk-proj-abcdefghijklmnopqrstuvwxyz123456", "sk-proj-abcdefghijklmnopqrstuvwxyz123456"),
    ("model key sk-ant-api03-abcdefghijklmnopqrstuvwxyz", "sk-ant-api03-abcdefghijklmnopqrstuvwxyz"),
    ("token ghp_abcdefghijklmnopqrstuvwxyz0123456789 rejected", "ghp_abcdefghijklmnopqrstuvwxyz0123456789"),
    ("pat github_pat_11ABCDEFG0123456789_abcdefghijklmnop", "github_pat_11ABCDEFG0123456789_abcdefghijklmnop"),
    ("slack xoxb-1234567890-abcdefghijkl", "xoxb-1234567890-abcdefghijkl"),
    ("aws AKIAIOSFODNN7EXAMPLE", "AKIAIOSFODNN7EXAMPLE"),
    ("bot 123456789:AAHdqTcvCH1vGWJxfSeofSAs0K5PALDsaw", "123456789:AAHdqTcvCH1vGWJxfSeofSAs0K5PALDsaw"),
    ("postgres://admin:s3cr3tpass@db.internal:5432/app", "s3cr3tpass"),
    ("clone https://user:supersecrettoken@github.com/org/repo.git", "supersecrettoken"),
    ("api_key=abcd1234efgh&x=1", "abcd1234efgh"),
    ("password: hunter2hunter2", "hunter2hunter2"),
    ("private_key: abcdef0123456789", "abcdef0123456789"),
    ("-----BEGIN RSA PRIVATE KEY-----\nMIIEow\n-----END RSA PRIVATE KEY-----", "MIIEow"),
])
def test_redact_secrets_removes_credentials(raw, secret):
    redacted = redact_secrets(raw)
    assert secret not in redacted
    assert "[REDACTED]" in redacted


@pytest.mark.parametrize("text", [
    "Researched token budget for 3 tasks",
    "task_id=abc123 status=done",
    "Cloned https://github.com/org/repo.git at commit abcdef",
    "Refreshed 2 tokens; password prompt dismissed by user",
    "level=PASS score: 95 reason=ok",
])
def test_redact_secrets_leaves_ordinary_text_untouched(text):
    assert redact_secrets(text) == text


def test_logged_messages_and_exceptions_are_redacted_on_disk(monkeypatch, tmp_path):
    monkeypatch.setattr(logging_config, "_get_log_dir", lambda: tmp_path)
    monkeypatch.setattr(sys, "stdout", _cp1252_stream())
    log = logging_config.get_logger("work_buddy.test.redaction")
    secret = "sk-live-1234567890abcdefghijklmnop"
    log.info("calling provider with key=%s", secret)
    try:
        raise RuntimeError(f"upstream rejected api_key={secret}")
    except RuntimeError:
        log.exception("request failed")
    for handler in logging.getLogger("work_buddy").handlers:
        handler.flush()
    content = (tmp_path / "work_buddy.log").read_text(encoding="utf-8")
    assert secret not in content
    assert "request failed" in content
    assert content.count("[REDACTED]") >= 2


# ---------------------------------------------------------------------------
# Secret redaction
# ---------------------------------------------------------------------------

from work_buddy.logging_config import redact_secrets  # noqa: E402


@pytest.mark.parametrize("raw,secret", [
    ("authorization: Bearer eyJhbGciOiJIUzI1NiJ9.eyJzdWIiOiIxMjM0NTY3ODkwIn0.abcdefghijklmnop",
     "eyJhbGciOiJIUzI1NiJ9"),
    ("OPENAI_API_KEY=sk-proj-abcdefghijklmnopqrstuvwxyz123456", "sk-proj-abcdefghijklmnopqrstuvwxyz123456"),
    ("model key sk-ant-api03-abcdefghijklmnopqrstuvwxyz", "sk-ant-api03-abcdefghijklmnopqrstuvwxyz"),
    ("token ghp_abcdefghijklmnopqrstuvwxyz0123456789 rejected", "ghp_abcdefghijklmnopqrstuvwxyz0123456789"),
    ("pat github_pat_11ABCDEFG0123456789_abcdefghijklmnop", "github_pat_11ABCDEFG0123456789_abcdefghijklmnop"),
    ("slack xoxb-1234567890-abcdefghijkl", "xoxb-1234567890-abcdefghijkl"),
    ("aws AKIAIOSFODNN7EXAMPLE", "AKIAIOSFODNN7EXAMPLE"),
    ("bot 123456789:AAHdqTcvCH1vGWJxfSeofSAs0K5PALDsaw", "123456789:AAHdqTcvCH1vGWJxfSeofSAs0K5PALDsaw"),
    ("postgres://admin:s3cr3tpass@db.internal:5432/app", "s3cr3tpass"),
    ("clone https://user:supersecrettoken@github.com/org/repo.git", "supersecrettoken"),
    ("api_key=abcd1234efgh&x=1", "abcd1234efgh"),
    ("password: hunter2hunter2", "hunter2hunter2"),
    ("private_key: abcdef0123456789", "abcdef0123456789"),
    ("-----BEGIN RSA PRIVATE KEY-----\nMIIEow\n-----END RSA PRIVATE KEY-----", "MIIEow"),
])
def test_redact_secrets_removes_credentials(raw, secret):
    redacted = redact_secrets(raw)
    assert secret not in redacted
    assert "[REDACTED]" in redacted


@pytest.mark.parametrize("text", [
    "Researched token budget for 3 tasks",
    "task_id=abc123 status=done",
    "Cloned https://github.com/org/repo.git at commit abcdef",
    "Refreshed 2 tokens; password prompt dismissed by user",
    "level=PASS score: 95 reason=ok",
])
def test_redact_secrets_leaves_ordinary_text_untouched(text):
    assert redact_secrets(text) == text


def test_logged_messages_and_exceptions_are_redacted_on_disk(monkeypatch, tmp_path):
    monkeypatch.setattr(logging_config, "_get_log_dir", lambda: tmp_path)
    monkeypatch.setattr(sys, "stdout", _cp1252_stream())
    log = logging_config.get_logger("work_buddy.test.redaction")
    secret = "sk-live-1234567890abcdefghijklmnop"
    log.info("calling provider with key=%s", secret)
    try:
        raise RuntimeError(f"upstream rejected api_key={secret}")
    except RuntimeError:
        log.exception("request failed")
    for handler in logging.getLogger("work_buddy").handlers:
        handler.flush()
    content = (tmp_path / "work_buddy.log").read_text(encoding="utf-8")
    assert secret not in content
    assert "request failed" in content
    assert content.count("[REDACTED]") >= 2
