## Python API Reference

Extensive symbol dump that lists docstrings, source codes is available [here](/development/symbols/).

> [!WARNING]
> The API might change, hopefully not too much.
>
> Not all variables are dumped in the symbol index; only [core.base](/development/symbols/core.base) and [core.constants](/development/symbols/core.constants) include them to keep the documentation focused.

Following are necesities for modders, briefly explained:

### `script.py` template

If and when there is a specific behavior to be automated you can include a Python script along with your mod. Use the bootstrap below to make Minify's own modules importable when running the script from a different working directory.

Appending a suffix to your script's name changes when it runs:

| Script                      | When it runs                                                        |
| --------------------------- | ------------------------------------------------------------------- |
| `script.py`                 | For each active mod while a patch is built.                         |
| `script_initial.py`         | Once at startup, before any patching.                               |
| `script_after_decompile.py` | After assets are decompiled.                                        |
| `script_after_recompile.py` | After assets are recompiled.                                        |
| `script_after_patch.py`     | After the patch is written.                                         |
| `script_prelaunch.py`       | During the `prelaunch` command, before Dota 2 starts.               |
| `script_uninstall.py`       | When the mod is uninstalled.                                        |
| `script_utility.py`         | Never automatically; its functions are called by `button` settings. |

```python
import os
import sys
from pathlib import Path

mod_dir = Path(__file__).resolve().parent
minify_root = mod_dir.parents[1]

os.chdir(minify_root)
if str(minify_root) not in sys.path:
    sys.path.insert(0, str(minify_root))

# Import Minify modules after adding minify_root to sys.path.
# from core import base, config, fs, output
# import helper


def main():
    pass


if __name__ == "__main__":
    main()
```

The Minify runner imports the script and calls its `main()` function, so keep hook logic in `main()` (not only under the `__main__` guard). Adding Minify's source directory to `sys.path` enables project imports but does not install third-party packages or change the Python interpreter. For standalone runs from a repository checkout, use `uv run --project <repository-root> python <path-to-script>` or activate that checkout's virtual environment. Do not hard-code `.venv`/`site-packages` paths. See [CONTRIBUTING.md](https://github.com/Egezenn/dota2-minify/blob/main/CONTRIBUTING.md) for the development setup.

### Platform & Version Utilities

When writing scripts, you often need to handle platform differences or check for app compatibility. The [Minify/core/base.py](/development/symbols/core.base) module provides several pre-calculated variables for this:

- **[`VERSION`](/development/symbols/core.base#version)**: The current Minify version string. Use `patch.manifest_utils.is_version_at_least(VERSION, ">=1.13")` for compatibility checks; the requirement supports `>=`, `<=`, `>`, `<`, and `==`, comma-separated.
- **[`OS`](/development/symbols/core.base#os)**: The current operating system name.
- **[`is_win`](/development/symbols/core.base#is_win)**, **[`is_linux`](/development/symbols/core.base#is_linux)**, **[`is_mac`](/development/symbols/core.base#is_mac)**: Boolean flags for platform checks.
- **[`MACHINE`](/development/symbols/core.base#machine)**: The hardware architecture (e.g., `x86_64`, `arm64`).
- **[`ARCHITECTURE`](/development/symbols/core.base#architecture)**: Either `64bit` or `32bit`.

#### Example: Platform & Version checks

```python
from core import base
from patch import manifest_utils

# Compatibility check
if not manifest_utils.is_version_at_least(base.VERSION, "1.13.1"):
    raise SystemExit("This script requires Minify 1.13.1 or newer.")

# Platform-specific logic
if base.is_win:
    # Windows specific code
    pass
elif base.is_linux:
    # Linux specific code
    pass

# Handling ARM devices
if base.MACHINE in ["aarch64", "arm64"]:
    # ARM specific logic
    pass
```

### Common Paths

You can find the standard directories and executable paths in [Minify/core/base.py](/development/symbols/core.base):

- **[`mods_dir`](/development/symbols/core.base#mods_dir)**: The root directory where all mods are stored (`mods`).
- **[`config_dir`](/development/symbols/core.base#config_dir)**: Where configuration files and mod-specific assets are kept (`config`).

#### Example: Common Paths

```python
import os

from core import base

# Accessing the mods directory (Minify runs from its own root)
mods_path = os.path.abspath(base.mods_dir)

# A file inside the config directory
mod_file = os.path.join(base.config_dir, "file_needed_for_my_mod")
```

### Configuration Management

The [Minify/core/config.py](/development/symbols/core.config) module provides easy access to the application's global setting and individual mod configurations:

- **[`get(key, default_value)`](/development/symbols/core.config#getkey-default_value)**: Retrieve a value from the main config. If it doesn't exist, it is created with the `default_value`.
- **[`set(key, value)`](/development/symbols/core.config#setkey-value)**: Update a value in the main config.
- **[`get_mod(mod_name, default)`](/development/symbols/core.config#get_modmod_name-default)**: Get the configuration dictionary for a specific mod.
- **[`set_mod(mod_name, config_data)`](/development/symbols/core.config#set_modmod_name-config_data)**: Save configuration data for a specific mod.

#### Example: Configuration Management

```python
from core import config

# Get a global setting
is_debug = config.get("debug_env", False)

# Store a custom persistent value
config.set("my_mod_last_run", "2024-04-13")

# Access mod-specific settings
my_config = config.get_mod("my_mod_name")
my_config["enabled"] = True
config.set_mod("my_mod_name", my_config)
```

### Dota 2 Environment Paths

The [Minify/core/constants.py](/development/symbols/core.constants) module contains absolute paths to critical Dota 2 and Minify directories, resolved using the user's Steam library:

- **[`minify_dota_compile_input_path`](/development/symbols/core.constants#minify_dota_compile_input_path)**: The source directory for mod compilation (Addons content).
- **[`minify_dota_compile_output_path`](/development/symbols/core.constants#minify_dota_compile_output_path)**: The destination directory for compiled assets (Addons game).
- **[`minify_dota_tools_required_path`](/development/symbols/core.constants#minify_dota_tools_required_path)**: Path required for Dota 2 Workshop Tools interaction.
- **[`minify_default_dota_pak_output_path`](/development/symbols/core.constants#minify_default_dota_pak_output_path)**: Default location where Minify exports patched VPKs.
- **[`dota2_executable`](/development/symbols/core.constants#dota2_executable)**: Path to the `dota2.exe` (or platform equivalent).
- **[`dota2_tools_executable`](/development/symbols/core.constants#dota2_tools_executable)**: Path to the Dota 2 configuration/tools launcher.
- **[`dota_game_pak_path`](/development/symbols/core.constants#dota_game_pak_path)**: Path to the main `pak01_dir.vpk`.
- **[`dota_core_pak_path`](/development/symbols/core.constants#dota_core_pak_path)**: Path to the core engine `pak01_dir.vpk`.
- **[`dota_resource_compiler_path`](/development/symbols/core.constants#dota_resource_compiler_path)**: Path to the `resourcecompiler.exe`.

### Steam Integration

The [Minify/core/steam.py](/development/symbols/core.steam) module handles Steam path discovery and user management. Its module-level variables (not listed in the symbol dump) include:

- **`ROOT`**: The absolute path to the Steam installation directory.
- **`LIBRARY`**: The absolute path to the Steam library containing Dota 2.
- **`current_steam_id`**: The Steam32 ID of the currently active account (or the first found if not set).

### Mod Information

Access real-time information about the loaded mods:

- **[`visually_available_mods`](/development/symbols/core.constants#visually_available_mods)**: A list of mods that are currently visible and selectable in the UI.

### Utility Functions

Miscellaneous utilities to help with common script tasks:

- **[`open_thing(path, args)`](/development/symbols/core.fs#open_thingpath-args)**: (from `core.fs`) Opens a file, directory, or executable in the system's default application. Handles platform differences automatically.
- **[`move_path(src, dst)`](/development/symbols/core.fs#move_pathsrc-dst)**: Safely move or rename a file or directory, handling permissions automatically.
- **[`remove_path(*paths)`](/development/symbols/core.fs#remove_path)**: Recursively delete files or directories, handling permissions and skipping missing paths.
- **[`create_dirs(*paths)`](/development/symbols/core.fs#create_dirs)**: Recursively creates directories (like `mkdir -p`).
- **[`download_file(url, target_path, ...)`](/development/symbols/core.fs#download_fileurl-target_path-progress_tag-name-emit_progress-task_id-timeout-retries)**: Downloads a file from a URL. If a `progress_tag` is provided, it updates the UI with the download status.
- **[`extract_archive(archive_path, extract_dir, target_file)`](/development/symbols/core.fs#extract_archivearchive_path-extract_dir-target_file)**: Extracts a `.zip` or `.tar.gz` archive. Can optionally extract a single `target_file`.
- **[`get_file_type(path)`](/development/symbols/core.fs#get_file_typepath)**: Identifies the file type. It first checks magic bytes (e.g., `.png`, `.jpg`, `.webm`), and falls back to extracting the extension from the first dot in the filename if no known magic bytes are found.

### Logging

Use the application's logging system to report issues or informational messages:

- **[`write_warning(header)`](/development/symbols/core.log#write_warningheader)**: (from `core.log`) Writes a warning to the `logs/warnings.txt` file and displays it in the application's terminal.

### Context Managers & File Utilities

The [Minify/core/utils.py](/development/symbols/core.utils) module provides wrappers for safe execution and UTF-8 file handling:

- **[`try_pass()`](/development/symbols/core.utils#try_pass)**: A context manager that silently catches and ignores any exceptions within its block.
- **[`open_utf8(file, mode)`](/development/symbols/core.utils#open_utf8file-mode)**: A context manager that patches `builtins.open` to use UTF-8 encoding by default.
- **[`open_utf8R(file, mode)`](/development/symbols/core.utils#open_utf8rfile-mode)**: similar to `open_utf8`, but also uses `errors="replace"` to handle corrupted or non-UTF-8 characters safely.

#### Example: Safe File Reading

```python
from core import utils

# Silently ignore errors if the file is missing or locked
with utils.try_pass():
    with utils.open_utf8R("some_risky_file.txt", "r") as f:
        content = f.read()
```

### Global Application State

The [Minify/helper.py](/development/symbols/helper) module tracks the current session's state:

- **`output_path`**: The absolute path where the main VPK will be exported. It tracks the final destination and is dynamically set based on the user's settings.

#### Example: Checking Output Path

```python
import helper

print(f"VPKs will be saved to: {helper.output_path}")
```

### Dota 2 Asset Compilation

The [Minify/helper.py](/development/symbols/helper) module includes tools for compiling raw assets for the Source 2 engine:

- **[`compile_assets(input_path, output_path, pak_path)`](/development/symbols/helper#compile_assetsinput_path-output_path-pak_path)**: A wrapper for the Dota 2 Resource Compiler. It automatically handles image compilation, creates necessary XML references, and can optionally package the result into a `.vpk`.

### Terminal UI

Interact with the application's built-in terminal window from your scripts:

- **[`add_text(text_or_id, *args, msg_type, indent)`](/development/symbols/core.output#add_texttext_or_id)**: (from `core.output`) Adds a line of text to the terminal. If the string starts with `&`, it will be localized. Pass `msg_type` as a keyword argument: `msg_type="error"`, `"warning"`, or `"success"`.
- **[`add_separator()`](/development/symbols/core.output#add_separator)**: Adds a horizontal separator line to the terminal.
- **[`clean()`](/development/symbols/core.output#clean)**: Clears all history and text from the terminal window.

#### Example: Compiling and Logging

```python
import helper
from core import output

# Compile a folder of raw UI assets into a VPK
helper.compile_assets(input_path="my_raw_assets", pak_path="my_mod.vpk")

# Log the result to the UI
output.add_text("Compilation finished!", msg_type="success")
output.add_separator()
```

#### Example: File Operations

```python
import os

from core import constants, fs

# Open the main game pak location
fs.open_thing(os.path.dirname(constants.dota_game_pak_path))

# Check which mods are active
for mod in constants.visually_available_mods:
    print(f"Mod found: {mod}")
```
