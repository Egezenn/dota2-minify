import builtins
import contextlib
import functools
import json
import os
import re
import shutil
import uuid
from pathlib import Path
from typing import IO, Any

from core import base, fs

_real_open = builtins.open


def _keep_broken_states() -> None:
    """Keeps one copy of a states file we cannot read instead of silently overwriting it."""
    backup = f"{base.states_file_dir}.invalid"
    try:
        if not os.path.exists(backup):
            shutil.copy2(base.states_file_dir, backup)
    except OSError:
        pass


def read_states() -> dict:
    if os.path.exists(base.states_file_dir):
        try:
            with open_utf8R(base.states_file_dir) as f:
                states = json.load(f)
            # A hand-edited or truncated file can hold a list or `null`; callers expect
            # an object and `write_states` assigns keyed values into it.
            if not isinstance(states, dict):
                _keep_broken_states()
                return {}
            return states
        except (json.JSONDecodeError, OSError):
            _keep_broken_states()
            return {}
    return {}


def write_states(states_or_key: dict | str, value: Any = None) -> None:
    states = read_states()
    if isinstance(states_or_key, dict):
        states.update(states_or_key)
    elif isinstance(states_or_key, str):
        states[states_or_key] = value

    fs.create_dirs(base.cache_dir)
    with open_utf8R(base.states_file_dir, "w") as f:
        json.dump(states, f, indent=2)


def get_state(mod_name: str, key: str, default=None):
    states = read_states()
    mod_data = states.get(mod_name, {})
    # A hand-edited or corrupted states.json may hold a plain value instead of a section.
    if not isinstance(mod_data, dict):
        mod_data = {}
    if key not in mod_data and default is not None:
        mod_data[key] = default
        write_states(mod_name, mod_data)
    return mod_data.get(key, default)


def set_state(mod_name: str, key: str, value) -> None:
    states = read_states()
    mod_data = states.get(mod_name)
    if not isinstance(mod_data, dict):
        mod_data = {}
    mod_data[key] = value
    write_states(mod_name, mod_data)


def ignore_if_headless(func):
    @functools.wraps(func)
    def wrapper(*args, **kwargs):
        if base.HEADLESS:
            return None
        return func(*args, **kwargs)

    return wrapper


@contextlib.contextmanager
def try_pass():
    try:
        yield
    except Exception:
        pass


def open_utf8(file: Any, mode: str = "r", *args: Any, **kwargs: Any) -> IO[Any]:
    if "b" not in mode:
        kwargs.setdefault("encoding", "utf-8")
    return _real_open(file, mode, *args, **kwargs)


def open_utf8R(file: Any, mode: str = "r", *args: Any, **kwargs: Any) -> IO[Any]:
    if "b" not in mode:
        kwargs.setdefault("encoding", "utf-8")
        kwargs.setdefault("errors", "replace")
    return _real_open(file, mode, *args, **kwargs)


def hex_to_rgba(hex_str):
    try:
        hex_str = hex_str.lstrip("#")
        if len(hex_str) == 6:
            hex_str += "FF"
        elif len(hex_str) != 8:
            return [255, 255, 255, 255]
        return [int(hex_str[i : i + 2], 16) for i in (0, 2, 4, 6)]
    except (ValueError, IndexError, AttributeError):
        return [255, 255, 255, 255]


def rgba_to_hex(rgba):
    try:
        return "#{:02x}{:02x}{:02x}{:02x}".format(
            int(max(0, min(255, rgba[0]))),
            int(max(0, min(255, rgba[1]))),
            int(max(0, min(255, rgba[2]))),
            int(max(0, min(255, rgba[3]))),
        )
    except (TypeError, IndexError, ValueError):
        return "#ffffffff"


def parse_color(val):
    if isinstance(val, list):
        return val
    return hex_to_rgba(val if val and isinstance(val, str) else "#ffffffff")


def setup_system():
    import sys
    import conditions
    import helper

    from core import localization, log, migrations

    sys.excepthook = log.unhandled_handler()

    localization.load_headless()
    conditions.is_dota_running("&error_please_close_dota_terminal", "error")
    conditions.is_compiler_found()
    conditions.disable_workshop_mods()

    if base.HEADLESS:
        conditions.resolve_dependencies()

    try:
        import plugins

        plugins.initialize()
    except (ImportError, ModuleNotFoundError):
        pass

    helper.bulk_exec_script("initial", False)


def sanitize_win_path(name):
    return re.sub(r'[<>:"/\\|?*\x00-\x1f]', "_", name).rstrip(" .") or uuid.uuid4().hex[:8]


def _find_font_linux(font_name: str) -> str | None:
    import subprocess

    try:
        res = subprocess.run(["fc-match", "-f", "%{file}", font_name], capture_output=True, text=True, check=True)
        path = res.stdout.strip()
        if path and os.path.exists(path):
            return path
    except Exception:
        pass
    return None


def _normalize_filename(filename: str) -> str:
    stem = os.path.splitext(filename)[0]
    return stem.lower().replace(" ", "").replace("-", "").replace("_", "")


def find_system_font(font_name: str) -> str | None:
    normalized = font_name.lower().replace(" ", "").replace("-", "").replace("_", "")

    if base.is_win:
        windir = os.environ.get("windir", "C:\\Windows")
        font_dirs = [os.path.join(windir, "Fonts")]
    elif base.is_linux:
        result = _find_font_linux(font_name)
        if result:
            return result
        font_dirs = [
            "/usr/share/fonts",
            "/usr/local/share/fonts",
            os.path.expanduser("~/.fonts"),
            os.path.expanduser("~/.local/share/fonts"),
        ]
    elif base.is_mac:
        font_dirs = ["/System/Library/Fonts", "/Library/Fonts", os.path.expanduser("~/Library/Fonts")]
    else:
        return None

    for d in font_dirs:
        if not os.path.exists(d):
            continue
        for root, _, files in os.walk(d):
            for f in files:
                if f.lower().endswith((".ttf", ".otf")) and normalized in _normalize_filename(f):
                    return os.path.join(root, f)
    return None


def path_to_uri(file_path: str | Path) -> str:
    """Converts a local file path to a valid file:// URI cross-platform."""
    return Path(file_path).resolve().as_uri()
