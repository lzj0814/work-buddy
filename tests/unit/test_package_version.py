"""The package version is resolved lazily so `import work_buddy` stays cheap."""

from __future__ import annotations

import importlib.metadata

import pytest

import work_buddy


def test_version_attribute_resolves_like_installed_metadata():
    try:
        expected = importlib.metadata.version("work-buddy")
    except importlib.metadata.PackageNotFoundError:
        expected = "0.0.0"
    assert work_buddy.__version__ == expected
    from work_buddy import __version__  # from-import goes through module __getattr__
    assert __version__ == expected


def test_version_is_cached_after_first_read(monkeypatch):
    calls: list[str] = []
    real_version = importlib.metadata.version

    def counting_version(name: str) -> str:
        calls.append(name)
        return real_version(name)

    monkeypatch.setattr(work_buddy, "_VERSION", None)
    monkeypatch.setattr(importlib.metadata, "version", counting_version)
    assert work_buddy.__version__ == work_buddy.__version__
    assert calls == ["work-buddy"]


def test_unknown_package_attribute_raises_attribute_error():
    with pytest.raises(AttributeError):
        _ = work_buddy.not_a_real_attribute
