"""Truth blob existence/read helpers tolerate Windows long paths."""

from __future__ import annotations

import os

import pytest

from work_buddy.truth.store import blob_file_exists, read_blob_file_bytes
from work_buddy.utils.fs_path import fs_path


def test_blob_helpers_read_and_probe_short_paths(tmp_path):
    target = tmp_path / "blobs" / ("a" * 64)
    target.parent.mkdir()
    assert not blob_file_exists(target)
    target.write_bytes(b"payload")
    assert blob_file_exists(target)
    assert read_blob_file_bytes(target) == b"payload"


@pytest.mark.skipif(os.name != "nt", reason="Windows MAX_PATH behaviour")
def test_blob_helpers_work_past_max_path(tmp_path):
    parent = str(tmp_path) + os.sep + os.sep.join(["segment" + "x" * 45] * 3)
    os.makedirs(fs_path(parent), exist_ok=True)
    target = type(tmp_path)(parent) / ("b" * 64)
    assert len(str(target)) > 260
    assert not blob_file_exists(target)
    with open(fs_path(target), "wb") as handle:
        handle.write(b"long-path-payload")
    assert blob_file_exists(target)
    assert read_blob_file_bytes(target) == b"long-path-payload"
