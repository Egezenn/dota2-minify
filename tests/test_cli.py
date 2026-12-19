import importlib.util
import os
from unittest.mock import MagicMock
from unittest.mock import patch as mock_patch

import patch as patch_mod

main_path = os.path.abspath(os.path.join(os.path.dirname(__file__), "../Minify/__main__.py"))
spec = importlib.util.spec_from_file_location("minify_main", main_path)
minify_main = importlib.util.module_from_spec(spec)
spec.loader.exec_module(minify_main)

app = minify_main.app

from core import base  # noqa: E402
from typer.testing import CliRunner  # noqa: E402

runner = CliRunner()


def test_version_prints_base_version():
    result = runner.invoke(app, ["--version"])
    assert result.exit_code == 0
    assert base.VERSION in result.output


def test_patch_calls_patcher():
    with mock_patch.object(patch_mod, "patcher") as mock_patcher:
        result = runner.invoke(app, ["patch"])

    assert result.exit_code == 0
    mock_patcher.assert_called_once_with(number=66, mods_string=None)


def test_patch_accepts_number():
    with mock_patch.object(patch_mod, "patcher") as mock_patcher:
        result = runner.invoke(app, ["patch", "--number", "67"])

    assert result.exit_code == 0
    mock_patcher.assert_called_once_with(number=67, mods_string=None)


def test_patch_accepts_mods_string():
    with mock_patch.object(patch_mod, "patcher") as mock_patcher:
        result = runner.invoke(app, ["patch", "--mods-string", "Dark Terrain,Stat Site Buttons"])

    assert result.exit_code == 0
    mock_patcher.assert_called_once_with(number=66, mods_string="Dark Terrain,Stat Site Buttons")


def test_patch_rejects_invalid_number():
    with mock_patch.object(patch_mod, "patcher") as mock_patcher:
        result = runner.invoke(app, ["patch", "--number", "100"])

    assert result.exit_code == 2
    mock_patcher.assert_not_called()


def test_patch_accepts_config_and_mods_paths(tmp_path):
    cfg_file = str(tmp_path / "cfg.json")
    mods_file = str(tmp_path / "mods.json")
    with (
        mock_patch.object(patch_mod, "patcher"),
        mock_patch.object(base, "main_config_file_dir", base.main_config_file_dir),
        mock_patch.object(base, "mods_config_dir", base.mods_config_dir),
    ):
        result = runner.invoke(app, ["patch", "-c", cfg_file, "-m", mods_file])

        assert result.exit_code == 0
        assert base.main_config_file_dir == cfg_file
        assert base.mods_config_dir == mods_file


def test_patch_resolves_paths_against_original_cwd(tmp_path):
    with (
        mock_patch.object(patch_mod, "patcher"),
        mock_patch.object(base, "main_config_file_dir", base.main_config_file_dir),
        mock_patch.object(base, "mods_config_dir", base.mods_config_dir),
        mock_patch.object(base, "original_cwd", str(tmp_path), create=True),
    ):
        result = runner.invoke(app, ["patch", "-m", "based.json"])

        assert result.exit_code == 0
        assert base.mods_config_dir == str(tmp_path / "based.json")


def test_uninstall_calls_uninstaller():
    unins = MagicMock()
    with mock_patch.object(patch_mod, "unins", unins):
        result = runner.invoke(app, ["uninstall"])

    assert result.exit_code == 0
    unins.uninstall.assert_called_once()
    unins.wipe.assert_not_called()


def test_config_show_prints_config():
    import json as json_mod

    with (
        mock_patch.object(base, "main_config_file_dir", base.main_config_file_dir),
        mock_patch.object(
            minify_main._config, "read_json_file", return_value={"locale": "EN", "output_locale": "english"}
        ),
    ):
        result = runner.invoke(app, ["config", "-j"])

    assert result.exit_code == 0
    assert json_mod.loads(result.output) == {"locale": "EN", "output_locale": "english"}


def test_mods_show_outputs_valid_json():
    import json as json_mod

    with (
        mock_patch.object(base, "mods_config_dir", base.mods_config_dir),
        mock_patch.object(minify_main._config, "read_json_file", return_value={"Mod A": True, "Mod B": False}),
    ):
        result = runner.invoke(app, ["mods", "-j"])

    assert result.exit_code == 0
    assert json_mod.loads(result.output) == {"Mod A": True, "Mod B": False}


def test_config_prints_path(tmp_path):
    config_file = str(tmp_path / "minify_config.json")
    with mock_patch.object(base, "main_config_file_dir", config_file):
        result = runner.invoke(app, ["config", "-p"])

    assert result.exit_code == 0
    assert result.output.strip() == config_file


def test_mods_prints_path(tmp_path):
    mods_file = str(tmp_path / "mods.json")
    with (
        mock_patch.object(base, "mods_config_dir", base.mods_config_dir),
        mock_patch.object(base, "original_cwd", str(tmp_path), create=True),
    ):
        result = runner.invoke(app, ["mods", "-p", "-m", "mods.json"])

    assert result.exit_code == 0
    assert result.output.strip() == mods_file


def test_config_opens_default_config_in_editor(tmp_path):
    config_file = str(tmp_path / "minify_config.json")
    with (
        mock_patch.object(base, "main_config_file_dir", config_file),
        mock_patch("subprocess.run", return_value=MagicMock(returncode=0)) as mock_run,
    ):
        result = runner.invoke(app, ["config", "-e", "vim"])

    assert result.exit_code == 0
    mock_run.assert_called_once()
    args = mock_run.call_args.args[0]
    assert args[0] == "vim"
    assert args[1] == config_file


def test_mods_opens_mods_file_in_editor(tmp_path):
    mods_file = str(tmp_path / "mods.json")
    with (
        mock_patch.object(base, "mods_config_dir", base.mods_config_dir),
        mock_patch.object(base, "original_cwd", str(tmp_path), create=True),
        mock_patch("subprocess.run", return_value=MagicMock(returncode=0)) as mock_run,
    ):
        result = runner.invoke(app, ["mods", "-m", "mods.json", "-e", "vi"])

    assert result.exit_code == 0
    mock_run.assert_called_once()
    args = mock_run.call_args.args[0]
    assert args[0] == "vi"
    assert args[1] == mods_file


def test_uninstall_force_calls_wipe():
    unins = MagicMock()
    with mock_patch.object(patch_mod, "unins", unins):
        result = runner.invoke(app, ["uninstall", "-f"])

    assert result.exit_code == 0
    unins.wipe.assert_called_once()


def test_prelaunch_standalone_no_args():
    mock_file = MagicMock()
    mock_file.read.return_value = "version_123"
    mock_file.__enter__.return_value = mock_file
    mock_file.__exit__.return_value = None

    with (
        mock_patch.object(patch_mod, "patcher"),
        mock_patch.object(minify_main.utils, "open_utf8R", return_value=mock_file),
        mock_patch("subprocess.Popen") as mock_popen,
    ):
        result = runner.invoke(app, ["prelaunch"])

    assert result.exit_code == 0
    mock_popen.assert_not_called()


def test_prelaunch_with_trailing_game_args(tmp_path):
    mock_file = MagicMock()
    mock_file.read.return_value = "version_123"
    mock_file.__enter__.return_value = mock_file
    mock_file.__exit__.return_value = None

    mock_proc = MagicMock()
    mock_proc.wait.return_value = 0

    with (
        mock_patch.object(patch_mod, "patcher"),
        mock_patch.object(minify_main.utils, "open_utf8R", return_value=mock_file),
        mock_patch.object(base, "original_cwd", str(tmp_path), create=True),
        mock_patch("subprocess.Popen", return_value=mock_proc) as mock_popen,
    ):
        result = runner.invoke(app, ["prelaunch", "dota2.exe", "-novid", "-language", "dutch"])

    assert result.exit_code == 0
    mock_popen.assert_called_once_with(["dota2.exe", "-novid", "-language", "dutch"], cwd=str(tmp_path))
    mock_proc.wait.assert_called_once()


def test_prelaunch_runs_bulk_script_when_version_matches():
    mock_file = MagicMock()
    mock_file.read.return_value = "version_123"
    mock_file.__enter__.return_value = mock_file
    mock_file.__exit__.return_value = None

    with (
        mock_patch.object(minify_main.utils, "open_utf8R", return_value=mock_file),
        mock_patch.object(minify_main.os.path, "exists", return_value=True),
        mock_patch("helper.bulk_exec_script", return_value=False) as mock_bulk,
    ):
        result = runner.invoke(app, ["prelaunch"])

    assert result.exit_code == 0
    mock_bulk.assert_any_call("prelaunch")


def test_prelaunch_runs_patch_with_real_defaults():
    class FakeFile:
        def __init__(self, text):
            self.text = text

        def __enter__(self):
            return self

        def __exit__(self, *args):
            return None

        def read(self):
            return self.text

    def fake_open(path, *args, **kwargs):
        return FakeFile("version_123" if str(path) == base.dota_steam_inf_cache else "version_456")

    with (
        mock_patch.object(minify_main.utils, "open_utf8R", side_effect=fake_open),
        mock_patch.object(patch_mod, "patcher") as mock_patcher,
        mock_patch.object(minify_main._config, "set"),
    ):
        result = runner.invoke(app, ["prelaunch"])

    assert result.exit_code == 0
    mock_patcher.assert_called_once_with()


def test_prelaunch_handles_launch_error():
    mock_file = MagicMock()
    mock_file.read.return_value = "version_123"
    mock_file.__enter__.return_value = mock_file
    mock_file.__exit__.return_value = None

    with (
        mock_patch.object(patch_mod, "patcher"),
        mock_patch.object(minify_main.utils, "open_utf8R", return_value=mock_file),
        mock_patch("subprocess.Popen", side_effect=OSError("Exec format error")),
    ):
        result = runner.invoke(app, ["prelaunch", "nonexistent.exe"])

    assert result.exit_code == 1
    assert "Failed to launch game" in result.output
