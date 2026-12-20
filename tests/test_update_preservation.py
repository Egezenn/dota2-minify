"""Tests the guarantees that an update never destroys user data."""

import sys
from pathlib import Path

import pytest

from core import base, utils
from ui import Api


@pytest.fixture
def update_env(tmp_path, monkeypatch):
    """Isolates Api(...) filesystem access to a temporary application folder."""
    app_dir = tmp_path / "app"
    mods_dir = app_dir / "mods"
    mods_dir.mkdir(parents=True)

    monkeypatch.setattr(base, "base_dir", str(app_dir))
    monkeypatch.setattr(base, "mods_dir", str(mods_dir))

    states: dict = {}
    monkeypatch.setattr(utils, "read_states", lambda: dict(states))
    monkeypatch.setattr(utils, "write_states", lambda key, value: states.__setitem__(key, value))

    return app_dir, mods_dir, states


def _make_mod(path: Path, marker: str) -> Path:
    path.mkdir(parents=True)
    (path / "manifest.json").write_text(marker, encoding="utf-8")
    return path


def test_import_legacy_mods_keeps_user_mods(update_env):
    app_dir, mods_dir, states = update_env
    backup = app_dir / "mods_old_20250101_000000"
    _make_mod(backup / "My Custom Mod", "user")
    _make_mod(backup / "Dark Terrain", "user")
    official = _make_mod(mods_dir / "Dark Terrain", "official")

    api = Api()
    assert api.get_legacy_mods() == ["mods_old_20250101_000000/My Custom Mod"]

    result = api.import_legacy_mods(True)

    # A user mod that does not collide is moved back into mods/.
    assert result["migrated"] == ["My Custom Mod"]
    assert (mods_dir / "My Custom Mod" / "manifest.json").read_text(encoding="utf-8") == "user"

    # The freshly installed mod keeps its place ...
    assert (official / "manifest.json").read_text(encoding="utf-8") == "official"
    # ... while the user's version is parked instead of being deleted.
    parked = mods_dir / "_legacy_backup" / backup.name / "Dark Terrain" / "manifest.json"
    assert parked.read_text(encoding="utf-8") == "user"
    assert result["backed_up"] == ["mods_old_20250101_000000/Dark Terrain"]

    assert not backup.exists()
    assert backup.name in states["legacy_mods_handled"]
    assert api.get_legacy_mods() == []


def test_import_legacy_mods_discard_only_on_request(update_env):
    app_dir, mods_dir, states = update_env
    backup = app_dir / "mods_old_20250101_000000"
    _make_mod(backup / "My Custom Mod", "user")
    _make_mod(backup / "Other Mod", "user")

    api = Api()
    result = api.import_legacy_mods(False)

    assert result["removed"] == ["mods_old_20250101_000000/My Custom Mod", "mods_old_20250101_000000/Other Mod"]
    assert not (mods_dir / "My Custom Mod").exists()
    assert not backup.exists()
    assert api.get_legacy_mods() == []


def test_import_legacy_mods_prefers_the_newest_backup(update_env):
    app_dir, mods_dir, states = update_env
    old_backup = app_dir / "mods_old_20240101_000000"
    new_backup = app_dir / "mods_old_20250101_000000"
    _make_mod(old_backup / "My Custom Mod", "old")
    _make_mod(new_backup / "My Custom Mod", "new")

    api = Api()
    result = api.import_legacy_mods(True)

    # The most recent copy becomes the active mod; the older one is parked, not deleted.
    assert (mods_dir / "My Custom Mod" / "manifest.json").read_text(encoding="utf-8") == "new"
    assert result["migrated"] == ["My Custom Mod"]
    parked = mods_dir / "_legacy_backup" / old_backup.name / "My Custom Mod" / "manifest.json"
    assert parked.read_text(encoding="utf-8") == "old"
    assert not old_backup.exists()
    assert not new_backup.exists()


def test_import_legacy_mods_discard_keeps_colliding_copies(update_env):
    app_dir, mods_dir, states = update_env
    backup = app_dir / "mods_old_20250101_000000"
    _make_mod(backup / "My Custom Mod", "user")
    _make_mod(backup / "Dark Terrain", "user edits")
    official = _make_mod(mods_dir / "Dark Terrain", "official")

    api = Api()
    # The dialog only lists the mod that does not collide.
    assert api.get_legacy_mods() == ["mods_old_20250101_000000/My Custom Mod"]

    result = api.import_legacy_mods(False)

    assert result["removed"] == ["mods_old_20250101_000000/My Custom Mod"]
    # The copy the user was never asked about is parked instead of deleted.
    parked = mods_dir / "_legacy_backup" / backup.name / "Dark Terrain" / "manifest.json"
    assert parked.read_text(encoding="utf-8") == "user edits"
    assert (official / "manifest.json").read_text(encoding="utf-8") == "official"


def test_import_legacy_mods_without_backups_is_a_noop(update_env):
    api = Api()
    assert api.get_legacy_mods() == []
    assert api.import_legacy_mods(True) == {"migrated": [], "backed_up": [], "removed": []}


def test_install_kind_detection(tmp_path, monkeypatch):
    executable = tmp_path / "Minify.exe"
    executable.touch()

    monkeypatch.setattr(base, "FROZEN", False)
    assert Api.get_install_kind() == "source"

    monkeypatch.setattr(base, "FROZEN", True)
    monkeypatch.setattr(base, "is_win", True)
    monkeypatch.setattr(sys, "executable", str(executable))

    # No uninstaller next to the executable: the build works as a portable copy.
    assert Api.get_install_kind() == "portable"

    (tmp_path / "unins000.exe").touch()
    assert Api.get_install_kind() == "installed"

    # A frozen Linux build must ask for the release archive, not for a Windows portable.
    monkeypatch.setattr(base, "is_win", False)
    assert Api.get_install_kind() == "linux"
