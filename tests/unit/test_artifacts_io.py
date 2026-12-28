"""Atomic artifact writes, including paths near Windows' MAX_PATH limit."""

from __future__ import annotations

import os

import pytest

from work_buddy.artifacts import io as artifact_io
from work_buddy.utils.fs_path import fs_path


def test_atomic_write_roundtrip_and_overwrite(tmp_path):
    target = tmp_path / "nested" / "record.json"
    artifact_io.atomic_write_text(target, '{"value": 1}')
    artifact_io.atomic_write_text(target, '{"value": 2}')
    assert target.read_text(encoding="utf-8") == '{"value": 2}'
    assert [p.name for p in target.parent.iterdir()] == ["record.json"]


def test_atomic_write_failure_keeps_original_and_removes_temp(monkeypatch, tmp_path):
    target = tmp_path / "record.bin"
    target.write_bytes(b"original")

    def fail_replace(src, dst):
        raise OSError("disk full")

    monkeypatch.setattr(artifact_io.os, "replace", fail_replace)
    with pytest.raises(OSError, match="disk full"):
        artifact_io.atomic_write_bytes(target, b"replacement")
    assert target.read_bytes() == b"original"
    assert [p.name for p in tmp_path.iterdir()] == ["record.bin"]


def test_fs_path_prefixes_long_windows_paths_only():
    long_path = "C:" + os.sep + os.sep.join(["segment" + "x" * 40] * 6) + os.sep + "a.bin"
    original = os.name
    try:
        os.name = "nt"
        converted = fs_path(long_path)
        assert converted.startswith("\\\\?\\")
        assert fs_path(converted) == converted
        unc = fs_path("\\\\server\\share\\" + os.sep.join(["segment" + "x" * 40] * 6) + os.sep + "a.bin")
        assert unc.startswith("\\\\?\\UNC\\")
        short = "C:" + os.sep + "short" + os.sep + "a.bin"
        assert fs_path(short) == short
    finally:
        os.name = original


@pytest.mark.skipif(os.name != "nt", reason="Windows MAX_PATH behaviour")
def test_atomic_write_works_when_target_exceeds_max_path(tmp_path):
    parent = str(tmp_path) + os.sep + os.sep.join(["segment" + "x" * 45] * 3)
    target = artifact_io.Path(parent) / ("blob-" + "a" * 64 + ".bin")
    assert len(str(target)) > 260
    artifact_io.atomic_write_bytes(target, b"first")
    artifact_io.atomic_write_bytes(target, b"second")
    with open(fs_path(target), "rb") as handle:
        assert handle.read() == b"second"
    assert len(os.listdir(fs_path(parent))) == 1
