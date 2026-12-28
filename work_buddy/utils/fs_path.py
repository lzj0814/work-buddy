"""os-level path strings that stay valid near Windows' MAX_PATH limit.

``os.open``/``os.replace``/``os.stat`` on Windows fail with
``FileNotFoundError`` (or WinError 206) once a path crosses 260 characters
unless it carries the extended-length ``\\\\?\\`` prefix. Paths produced here
are for os-level calls only; use plain ``Path`` objects for display and
comparison so the prefix never leaks into stored identifiers.
"""

from __future__ import annotations

import os
from pathlib import Path

#: Absolute-path length at which Windows switches to the extended-length form.
#: Below the 260 limit on purpose: callers append temp-file names and suffixes.
WINDOWS_LONG_PATH_THRESHOLD = 240


def fs_path(path: Path | str) -> str:
    """Return a path string for os-level calls, extended on Windows when long."""
    text = str(path)
    if os.name != "nt" or text.startswith("\\\\?\\"):
        return text
    absolute = os.path.abspath(text)
    if len(absolute) < WINDOWS_LONG_PATH_THRESHOLD:
        return text
    if absolute.startswith("\\\\"):
        return "\\\\?\\UNC\\" + absolute[2:]
    return "\\\\?\\" + absolute
