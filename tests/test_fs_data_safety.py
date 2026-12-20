"""Tests for filesystem/download/log helpers that used to lose data or leak paths."""

import io
import zipfile
from pathlib import Path

import pytest

from core import base, fs, utils


class _FakeResponse:
    def __init__(self, chunks: list[bytes], total_size: int, content_encoding: str | None = None) -> None:
        self._chunks = chunks
        self.headers = {"content-length": str(total_size)}
        if content_encoding:
            self.headers["content-encoding"] = content_encoding

    def raise_for_status(self) -> None:
        return None

    def iter_content(self, chunk_size: int = 8192):
        yield from self._chunks


def test_download_file_rejects_truncated_body(tmp_path, monkeypatch):
    target = tmp_path / "Minify-Setup.exe"
    response = _FakeResponse([b"a" * 10], total_size=20)

    monkeypatch.setattr(fs.requests, "get", lambda *args, **kwargs: response)
    monkeypatch.setattr(fs.time, "sleep", lambda *args: None)

    assert fs.download_file("https://example.invalid/setup.exe", str(target), emit_progress=False) is False
    assert not target.exists()
    assert not (tmp_path / "Minify-Setup.exe.part").exists()


def test_download_file_ignores_size_for_compressed_responses(tmp_path, monkeypatch):
    target = tmp_path / "tools.zip"
    # Compressed bodies report the encoded size, which is larger than what is received.
    response = _FakeResponse([b"decoded"], total_size=99, content_encoding="gzip")

    monkeypatch.setattr(fs.requests, "get", lambda *args, **kwargs: response)

    assert fs.download_file("https://example.invalid/tools.zip", str(target), emit_progress=False) is True
    assert target.read_bytes() == b"decoded"


def test_download_file_keeps_complete_body(tmp_path, monkeypatch):
    target = tmp_path / "Minify-Setup.exe"
    response = _FakeResponse([b"abcde", b"fghij"], total_size=10)

    monkeypatch.setattr(fs.requests, "get", lambda *args, **kwargs: response)

    assert fs.download_file("https://example.invalid/setup.exe", str(target), emit_progress=False) is True
    assert target.read_bytes() == b"abcdefghij"


def test_extract_archive_skips_entries_outside_the_target(tmp_path):
    archive = tmp_path / "tools.zip"
    with zipfile.ZipFile(archive, "w") as zip_ref:
        zip_ref.writestr("nested/ok.txt", "ok")
        zip_ref.writestr("../../escaped.txt", "nope")

    extract_dir = tmp_path / "out"
    extract_dir.mkdir()

    # The safe entries are still extracted, but a partial result must not be reported as
    # success: callers replace an installed mod with whatever lands on disk.
    assert fs.extract_archive(str(archive), str(extract_dir)) is False
    assert (extract_dir / "nested" / "ok.txt").read_text() == "ok"
    assert not (tmp_path / "escaped.txt").exists()


def test_restore_directory_keeps_backup_when_copy_fails(tmp_path, monkeypatch):
    source = tmp_path / "fonts"
    backup = tmp_path / "backup" / "fonts"
    source.mkdir()
    backup.mkdir(parents=True)
    (source / "mod_font.ttf").write_bytes(b"mod")
    (backup / "original.ttf").write_bytes(b"original")

    def failing_copy(src, dst, *args, **kwargs):
        raise OSError("locked")

    monkeypatch.setattr(fs.shutil, "copy2", failing_copy)

    assert fs.restore_directory(str(source), str(backup)) is False

    # The only remaining copy must survive, and a retry has to be able to finish the job.
    assert (backup / "original.ttf").read_bytes() == b"original"

    monkeypatch.undo()
    assert fs.restore_directory(str(source), str(backup)) is True
    assert (source / "original.ttf").read_bytes() == b"original"
    assert not backup.exists()


def test_restore_directory_removes_empty_backup(tmp_path):
    source = tmp_path / "fonts"
    backup = tmp_path / "backup" / "fonts"
    source.mkdir()
    backup.mkdir(parents=True)
    (backup / "original.ttf").write_bytes(b"original")

    fs.restore_directory(str(source), str(backup))

    assert (source / "original.ttf").read_bytes() == b"original"
    assert not backup.exists()


def test_read_states_ignores_non_object_root(tmp_path, monkeypatch):
    """A truncated or hand-edited states.json must not make every write crash."""
    states_file = tmp_path / "cache" / "states.json"
    states_file.parent.mkdir(parents=True)
    monkeypatch.setattr(base, "states_file_dir", str(states_file))

    for content in ("[]", "null"):
        states_file.write_text(content, encoding="utf-8")
        assert utils.read_states() == {}

        utils.write_states("legacy_mods_handled", ["mods_old_1"])
        assert utils.read_states() == {"legacy_mods_handled": ["mods_old_1"]}

    # The unreadable file is preserved once instead of being silently overwritten.
    assert (tmp_path / "cache" / "states.json.invalid").read_text(encoding="utf-8") == "[]"


def test_get_state_survives_non_dict_section(monkeypatch):
    monkeypatch.setattr(utils, "read_states", lambda: {"some_flag": True})
    monkeypatch.setattr(utils, "write_states", lambda *args, **kwargs: None)

    assert utils.get_state("some_flag", "nested", "fallback") == "fallback"


def test_create_debug_zip_uses_relative_paths(tmp_path, monkeypatch):
    from core import base, log

    (tmp_path / "config").mkdir()
    (tmp_path / "config" / "minify_config.json").write_text("{}", encoding="utf-8")
    (tmp_path / "logs").mkdir()
    (tmp_path / "logs" / "warnings.txt").write_text("warn", encoding="utf-8")

    monkeypatch.chdir(tmp_path)
    monkeypatch.setattr(base, "main_config_file_dir", str(tmp_path / "config" / "minify_config.json"))
    monkeypatch.setattr(base, "mods_config_dir", str(tmp_path / "config" / "mods.json"))
    monkeypatch.setattr(base, "logs_dir", str(tmp_path / "logs"))
    monkeypatch.setattr(base, "HEADLESS", True)
    # Windows adds `diag.txt`; the path layout is what this test is about, so pin the
    # platform to keep the expected set identical everywhere.
    monkeypatch.setattr(base, "is_win", False)
    monkeypatch.setattr(fs, "open_thing", lambda *args, **kwargs: None)

    log.create_debug_zip()

    archives = list(tmp_path.glob("minify_debug_*.zip"))
    assert len(archives) == 1
    with zipfile.ZipFile(archives[0]) as zipf:
        names = set(zipf.namelist())

    assert names == {"config/minify_config.json", "logs/warnings.txt"}
