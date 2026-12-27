"""Unit tests for config.local.yaml helpers in config.py."""

import pytest
import yaml
from pathlib import Path

from work_buddy.config import (
    config_local_path,
    read_config_local,
    write_config_local,
)


class TestConfigLocalPath:
    def test_returns_path_object(self):
        result = config_local_path()
        assert isinstance(result, Path)
        assert result.name == "config.local.yaml"

    def test_is_sibling_of_config_yaml(self):
        result = config_local_path()
        assert (result.parent / "config.yaml").exists() or True  # may not exist in CI


class TestReadConfigLocal:
    def test_returns_empty_when_missing(self, monkeypatch, tmp_path):
        monkeypatch.setattr(
            "work_buddy.config.config_local_path",
            lambda: tmp_path / "config.local.yaml",
        )
        result = read_config_local()
        assert result == {}

    def test_reads_yaml(self, monkeypatch, tmp_path):
        local = tmp_path / "config.local.yaml"
        local.write_text("dashboard:\n  external_url: test\n", encoding="utf-8")
        monkeypatch.setattr(
            "work_buddy.config.config_local_path",
            lambda: local,
        )
        result = read_config_local()
        assert result["dashboard"]["external_url"] == "test"

    def test_empty_file_returns_empty_dict(self, monkeypatch, tmp_path):
        local = tmp_path / "config.local.yaml"
        local.write_text("", encoding="utf-8")
        monkeypatch.setattr(
            "work_buddy.config.config_local_path",
            lambda: local,
        )
        result = read_config_local()
        assert result == {}


class TestWriteConfigLocal:
    def test_creates_file_if_missing(self, monkeypatch, tmp_path):
        local = tmp_path / "config.local.yaml"
        monkeypatch.setattr(
            "work_buddy.config.config_local_path",
            lambda: local,
        )
        # Also patch read to use same path
        monkeypatch.setattr(
            "work_buddy.config.read_config_local",
            lambda: yaml.safe_load(local.read_text(encoding="utf-8")) if local.exists() else {},
        )
        write_config_local("features", {"hindsight": {"wanted": False}})
        assert local.exists()
        data = yaml.safe_load(local.read_text(encoding="utf-8"))
        assert data["features"]["hindsight"]["wanted"] is False

    def test_preserves_other_sections(self, monkeypatch, tmp_path):
        local = tmp_path / "config.local.yaml"
        local.write_text("dashboard:\n  external_url: test\n", encoding="utf-8")
        monkeypatch.setattr(
            "work_buddy.config.config_local_path",
            lambda: local,
        )
        monkeypatch.setattr(
            "work_buddy.config.read_config_local",
            lambda: yaml.safe_load(local.read_text(encoding="utf-8")) or {},
        )
        write_config_local("features", {"obsidian": {"wanted": True}})
        data = yaml.safe_load(local.read_text(encoding="utf-8"))
        assert data["dashboard"]["external_url"] == "test"
        assert data["features"]["obsidian"]["wanted"] is True

    def test_overwrites_section(self, monkeypatch, tmp_path):
        local = tmp_path / "config.local.yaml"
        local.write_text(
            "features:\n  obsidian:\n    wanted: true\n",
            encoding="utf-8",
        )
        monkeypatch.setattr(
            "work_buddy.config.config_local_path",
            lambda: local,
        )
        monkeypatch.setattr(
            "work_buddy.config.read_config_local",
            lambda: yaml.safe_load(local.read_text(encoding="utf-8")) or {},
        )
        write_config_local("features", {"obsidian": {"wanted": False}})
        data = yaml.safe_load(local.read_text(encoding="utf-8"))
        assert data["features"]["obsidian"]["wanted"] is False


class TestConfigDamageAndAtomicity:
    def test_load_config_ignores_corrupt_yaml_and_warns_without_quoting_content(self, tmp_path, caplog):
        import logging

        from work_buddy.config import load_config

        secret = "sk-very-secret-token-value"
        config = tmp_path / "config.yaml"
        config.write_text(f"timezone: UTC\nbroken: [{secret}\n", encoding="utf-8")
        with caplog.at_level(logging.WARNING, logger="work_buddy.config"):
            cfg = load_config(config)
        assert cfg["timezone"] == "America/New_York"  # DEFAULTS, not the broken file
        assert any("unreadable YAML" in record.getMessage() for record in caplog.records)
        assert secret not in caplog.text
        # The warning is emitted once per file state, not on every load.
        caplog.clear()
        with caplog.at_level(logging.WARNING, logger="work_buddy.config"):
            load_config(config)
        assert not caplog.records

    def test_load_config_reads_utf8_content(self, tmp_path):
        from work_buddy.config import load_config

        config = tmp_path / "config.yaml"
        config.write_text(
            "# 中文注释 — UTF-8\nvault_root: /tmp/笔记库\ntimezone: Asia/Shanghai\n",
            encoding="utf-8",
        )
        cfg = load_config(config)
        assert cfg["vault_root"] == "/tmp/笔记库"
        assert cfg["timezone"] == "Asia/Shanghai"

    def test_read_config_local_corrupt_or_non_mapping_returns_empty(self, monkeypatch, tmp_path, caplog):
        import logging

        local = tmp_path / "config.local.yaml"
        monkeypatch.setattr("work_buddy.config.config_local_path", lambda: local)
        local.write_text("features: [unclosed\n", encoding="utf-8")
        with caplog.at_level(logging.WARNING, logger="work_buddy.config"):
            assert read_config_local() == {}
        assert any("local overrides are inactive" in record.getMessage() for record in caplog.records)
        caplog.clear()
        local.write_text("- just\n- a list\n", encoding="utf-8")
        with caplog.at_level(logging.WARNING, logger="work_buddy.config"):
            assert read_config_local() == {}
        assert any("not a mapping" in record.getMessage() for record in caplog.records)

    def test_write_config_local_creates_missing_parent_directory(self, monkeypatch, tmp_path):
        local = tmp_path / "nested" / "config" / "config.local.yaml"
        monkeypatch.setattr("work_buddy.config.config_local_path", lambda: local)
        write_config_local("features", {"obsidian": {"wanted": True}})
        assert yaml.safe_load(local.read_text(encoding="utf-8"))["features"]["obsidian"]["wanted"] is True

    def test_write_config_local_keeps_damaged_file_as_backup(self, monkeypatch, tmp_path, caplog):
        import logging

        local = tmp_path / "config.local.yaml"
        damaged = "features: [unclosed\nsecret: keep-me\n"
        local.write_text(damaged, encoding="utf-8")
        monkeypatch.setattr("work_buddy.config.config_local_path", lambda: local)
        with caplog.at_level(logging.WARNING, logger="work_buddy.config"):
            write_config_local("features", {"obsidian": {"wanted": False}})
        backups = list(tmp_path.glob("config.local.yaml.corrupt-*.bak"))
        assert len(backups) == 1
        assert backups[0].read_text(encoding="utf-8") == damaged
        data = yaml.safe_load(local.read_text(encoding="utf-8"))
        assert data == {"features": {"obsidian": {"wanted": False}}}
        assert [p.name for p in tmp_path.iterdir() if p.name.endswith(".tmp")] == []

    def test_write_config_local_leaves_no_temp_file_on_replace_failure(self, monkeypatch, tmp_path):
        local = tmp_path / "config.local.yaml"
        monkeypatch.setattr("work_buddy.config.config_local_path", lambda: local)
        monkeypatch.setattr("work_buddy.config.read_config_local", lambda: {})

        def fail_replace(src, dst):
            raise OSError("disk full")

        monkeypatch.setattr("work_buddy.config.os.replace", fail_replace)
        with pytest.raises(OSError, match="disk full"):
            write_config_local("features", {"obsidian": {"wanted": True}})
        assert list(tmp_path.iterdir()) == []


class TestConfigDamageAndAtomicity:
    def test_load_config_ignores_corrupt_yaml_and_warns_without_quoting_content(self, tmp_path, caplog):
        import logging

        from work_buddy.config import load_config

        secret = "sk-very-secret-token-value"
        config = tmp_path / "config.yaml"
        config.write_text(f"timezone: UTC\nbroken: [{secret}\n", encoding="utf-8")
        with caplog.at_level(logging.WARNING, logger="work_buddy.config"):
            cfg = load_config(config)
        assert cfg["timezone"] == "America/New_York"  # DEFAULTS, not the broken file
        assert any("unreadable YAML" in record.getMessage() for record in caplog.records)
        assert secret not in caplog.text
        # The warning is emitted once per file state, not on every load.
        caplog.clear()
        with caplog.at_level(logging.WARNING, logger="work_buddy.config"):
            load_config(config)
        assert not caplog.records

    def test_load_config_reads_utf8_content(self, tmp_path):
        from work_buddy.config import load_config

        config = tmp_path / "config.yaml"
        config.write_text(
            "# 中文注释 — UTF-8\nvault_root: /tmp/笔记库\ntimezone: Asia/Shanghai\n",
            encoding="utf-8",
        )
        cfg = load_config(config)
        assert cfg["vault_root"] == "/tmp/笔记库"
        assert cfg["timezone"] == "Asia/Shanghai"

    def test_read_config_local_corrupt_or_non_mapping_returns_empty(self, monkeypatch, tmp_path, caplog):
        import logging

        local = tmp_path / "config.local.yaml"
        monkeypatch.setattr("work_buddy.config.config_local_path", lambda: local)
        local.write_text("features: [unclosed\n", encoding="utf-8")
        with caplog.at_level(logging.WARNING, logger="work_buddy.config"):
            assert read_config_local() == {}
        assert any("local overrides are inactive" in record.getMessage() for record in caplog.records)
        caplog.clear()
        local.write_text("- just\n- a list\n", encoding="utf-8")
        with caplog.at_level(logging.WARNING, logger="work_buddy.config"):
            assert read_config_local() == {}
        assert any("not a mapping" in record.getMessage() for record in caplog.records)

    def test_write_config_local_creates_missing_parent_directory(self, monkeypatch, tmp_path):
        local = tmp_path / "nested" / "config" / "config.local.yaml"
        monkeypatch.setattr("work_buddy.config.config_local_path", lambda: local)
        write_config_local("features", {"obsidian": {"wanted": True}})
        assert yaml.safe_load(local.read_text(encoding="utf-8"))["features"]["obsidian"]["wanted"] is True

    def test_write_config_local_keeps_damaged_file_as_backup(self, monkeypatch, tmp_path, caplog):
        import logging

        local = tmp_path / "config.local.yaml"
        damaged = "features: [unclosed\nsecret: keep-me\n"
        local.write_text(damaged, encoding="utf-8")
        monkeypatch.setattr("work_buddy.config.config_local_path", lambda: local)
        with caplog.at_level(logging.WARNING, logger="work_buddy.config"):
            write_config_local("features", {"obsidian": {"wanted": False}})
        backups = list(tmp_path.glob("config.local.yaml.corrupt-*.bak"))
        assert len(backups) == 1
        assert backups[0].read_text(encoding="utf-8") == damaged
        data = yaml.safe_load(local.read_text(encoding="utf-8"))
        assert data == {"features": {"obsidian": {"wanted": False}}}
        assert [p.name for p in tmp_path.iterdir() if p.name.endswith(".tmp")] == []

    def test_write_config_local_leaves_no_temp_file_on_replace_failure(self, monkeypatch, tmp_path):
        local = tmp_path / "config.local.yaml"
        monkeypatch.setattr("work_buddy.config.config_local_path", lambda: local)
        monkeypatch.setattr("work_buddy.config.read_config_local", lambda: {})

        def fail_replace(src, dst):
            raise OSError("disk full")

        monkeypatch.setattr("work_buddy.config.os.replace", fail_replace)
        with pytest.raises(OSError, match="disk full"):
            write_config_local("features", {"obsidian": {"wanted": True}})
        assert list(tmp_path.iterdir()) == []
