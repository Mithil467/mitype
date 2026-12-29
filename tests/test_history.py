import pytest

from mitype import history


class TestShowHistory:
    def test_show_history_no_file(self, monkeypatch, tmp_path):
        history_file = tmp_path / ".mitype_history.csv"

        monkeypatch.setattr(history, "history_file_absolute_path", lambda: history_file)
        history.show_history(10)

    def test_show_history_file_empty(self, empty_history_file):
        history.show_history(10)


class TestGetHistoryRecords:
    def test_get_history_no_file(self, monkeypatch, tmp_path):
        history_file = tmp_path / ".mitype_history.csv"

        monkeypatch.setattr(history, "history_file_absolute_path", lambda: history_file)
        assert history.get_history_records(-1) == []

    def test_get_history_empty(self, empty_history_file):
        assert history.get_history_records(-1) == []

    def test_get_history_with_header_only(self, header_only_history_file):
        assert history.get_history_records(-1) == []

    def test_get_history(self, history_file):
        records = history.get_history_records(-1)

        assert len(records) == 100

    def test_get_history_only_some_records(self, history_file):
        records = history.get_history_records(10)

        assert len(records) == 10


class TestHistoryFilePath:
    def test_xdg_data_home_is_used_on_linux(self, monkeypatch, tmp_path):
        monkeypatch.setattr(history.sys, "platform", "linux")
        monkeypatch.setenv("HOME", str(tmp_path))
        monkeypatch.setenv("XDG_DATA_HOME", str(tmp_path / "xdg-data"))

        assert history.history_file_absolute_path() == str(
            tmp_path / "xdg-data" / "mitype" / "history.csv"
        )

    def test_relative_xdg_data_home_is_ignored(self, monkeypatch, tmp_path):
        monkeypatch.setattr(history.sys, "platform", "linux")
        monkeypatch.setenv("HOME", str(tmp_path))
        monkeypatch.setenv("XDG_DATA_HOME", "relative/path")

        assert history.history_file_absolute_path() == str(
            tmp_path / ".local" / "share" / "mitype" / "history.csv"
        )

    def test_existing_legacy_history_is_kept(self, monkeypatch, tmp_path):
        monkeypatch.setattr(history.sys, "platform", "linux")
        monkeypatch.setenv("HOME", str(tmp_path))
        monkeypatch.setenv("XDG_DATA_HOME", str(tmp_path / "xdg-data"))
        legacy = tmp_path / ".mitype_history.csv"
        legacy.write_text("ID,WPM,DATE,TIME,ACCURACY\n", encoding="utf-8")

        assert history.history_file_absolute_path() == str(legacy)

    def test_save_history_creates_parent_directory(self, monkeypatch, tmp_path):
        history_file = tmp_path / "mitype" / "history.csv"
        monkeypatch.setattr(
            history, "history_file_absolute_path", lambda: str(history_file)
        )

        history.save_history(1, 50.0, "100")

        assert history_file.is_file()
