"Crashlogs, warnings and debug zip creation"

import json
import os
import platform
import subprocess
import time
import traceback
import zipfile

import psutil

from core import base, output, utils


def write_crashlog(header=None, exc_type=None, exc_value=None, exc_traceback=None, handled=True):
    path = base.log_crashlog if handled else base.log_unhandled
    with utils.open_utf8R(path, "w") as file:
        if handled:
            if header:
                file.write(f"{header}\n\n{traceback.format_exc()}")
            else:
                file.write(traceback.format_exc())
        else:
            file.write("".join(traceback.format_exception(exc_type, exc_value, exc_traceback)))

    if base.FROZEN:
        create_debug_zip()


def write_warning(header=None, *args, **kwargs):
    if not os.path.exists(base.log_warnings):
        with utils.open_utf8R(base.log_warnings, "w") as file:
            pass

    exc = traceback.format_exc()
    if "NoneType: None" in exc and header is None:
        return

    console_message = ""
    with utils.open_utf8R(base.log_warnings, "a") as file:
        if "NoneType: None" not in exc:
            if header:
                console_message = f"{header}\n\n{exc}"
            else:
                console_message = exc
        else:
            console_message = f"{header}"

        file.write(f"{console_message}\n{'-' * 50}\n\n")

    if console_message:
        output.add_text(console_message, *args, msg_type="warning", **kwargs)


def unhandled_handler(handled=False):
    def handler(exc_type, exc_value, exc_traceback):
        return write_crashlog(
            handled=handled,
            exc_type=exc_type,
            exc_value=exc_value,
            exc_traceback=exc_traceback,
        )

    return handler


def _human_bytes(value) -> str:
    try:
        value = float(value)
    except (TypeError, ValueError):
        return "unknown"
    for unit in ("B", "KiB", "MiB", "GiB", "TiB"):
        if abs(value) < 1024 or unit == "TiB":
            return f"{int(value)} B" if unit == "B" else f"{value:.2f} {unit}"
        value /= 1024
    return "unknown"


def _format_vram(value) -> str:
    try:
        if isinstance(value, bytes):
            value = int.from_bytes(value[:8], "little")
        value = int(value)
    except (TypeError, ValueError):
        return ""
    if value <= 0:
        return ""
    return f"{value / (1024 * 1024):.0f} MiB"


def _cpu_model() -> str:
    try:
        import winreg

        with winreg.OpenKey(winreg.HKEY_LOCAL_MACHINE, r"HARDWARE\DESCRIPTION\System\CentralProcessor\0") as key:
            value = str(winreg.QueryValueEx(key, "ProcessorNameString")[0]).strip()
            if value:
                return value
    except Exception:
        pass
    return platform.processor() or platform.machine() or "unknown"


def _system_section() -> list[str]:
    try:
        build = platform.win32_ver()[1] or platform.version() or "unknown"
    except Exception:
        build = "unknown"
    return [
        "=== OS ===",
        f"system: {platform.system() or 'unknown'}",
        f"release: {platform.release() or 'unknown'}",
        f"version: {platform.version() or 'unknown'}",
        f"build: {build}",
        f"machine: {platform.machine() or 'unknown'}",
        f"architecture: {platform.architecture()[0] or 'unknown'}",
    ]


def _cpu_section() -> list[str]:
    return ["=== CPU ===", f"model: {_cpu_model()}"]


def _gpu_entries_windows() -> list[tuple[str, str, str]]:
    entries = []
    try:
        script = (
            "Get-CimInstance Win32_VideoController | "
            "Select-Object Name,DriverVersion,AdapterRAM | ConvertTo-Json -Compress"
        )
        result = subprocess.run(
            ["powershell", "-NoProfile", "-NonInteractive", "-Command", script],
            capture_output=True,
            text=True,
            timeout=15,
            creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0),
        )
        if result.returncode == 0 and result.stdout.strip():
            data = json.loads(result.stdout)
            if isinstance(data, dict):
                data = [data]
            for item in data:
                name = str(item.get("Name") or "").strip()
                if not name:
                    continue
                driver = str(item.get("DriverVersion") or "").strip()
                entries.append((name, driver, _format_vram(item.get("AdapterRAM"))))
    except Exception:
        pass
    return entries or _gpu_entries_windows_registry()


def _gpu_entries_windows_registry() -> list[tuple[str, str, str]]:
    entries = []
    try:
        import winreg
    except Exception:
        return entries

    def read_value(key, name):
        try:
            return winreg.QueryValueEx(key, name)[0]
        except OSError:
            return None

    try:
        root = winreg.OpenKey(
            winreg.HKEY_LOCAL_MACHINE, r"SYSTEM\CurrentControlSet\Control\Class\{4d36e968-e325-11ce-bfc1-08002be10318}"
        )
    except OSError:
        return entries

    with root:
        for index in range(64):
            try:
                sub_name = winreg.EnumKey(root, index)
            except OSError:
                break
            if not sub_name.isdigit():
                continue
            try:
                with winreg.OpenKey(root, sub_name) as sub_key:
                    name = read_value(sub_key, "DriverDesc")
                    if not name:
                        continue
                    driver = read_value(sub_key, "DriverVersion") or ""
                    vram = read_value(sub_key, "HardwareInformation.qwMemorySize")
                    if vram is None:
                        vram = read_value(sub_key, "AdapterRAM")
                    entries.append((str(name), str(driver), _format_vram(vram)))
            except OSError:
                continue
    return entries


def _gpu_section() -> list[str]:
    lines = ["=== GPU ==="]
    try:
        entries = _gpu_entries_windows()
    except Exception as error:
        lines.append(f"(query failed on {base.OS}: {error})")
        return lines
    if not entries:
        lines.append("(none found)")
        return lines
    for index, (name, driver, vram) in enumerate(entries):
        parts = [f"[{index}] {name or 'unknown'}"]
        if driver:
            parts.append(f"driver {driver}")
        if vram:
            parts.append(f"vram {vram}")
        lines.append(" | ".join(parts))
    return lines


def _ram_section() -> list[str]:
    lines = ["=== RAM ==="]
    try:
        lines.append(f"total: {_human_bytes(psutil.virtual_memory().total)}")
    except Exception:
        lines.append("total: unknown")
    return lines


def build_diagnostics() -> str:
    "Builds the contents of diag.txt included in debug zips. Every section is independently guarded."
    lines = [f"minify: {base.VERSION}", ""]
    sections = (
        _system_section,
        _cpu_section,
        _gpu_section,
        _ram_section,
    )
    for section in sections:
        try:
            lines.extend(section())
        except Exception as error:
            lines.append(f"(section failed: {error})")
        lines.append("")
    return "\n".join(lines).rstrip() + "\n"


def create_debug_zip():
    import ui

    from core import fs

    with utils.try_pass():
        timestamp = time.strftime("%Y%m%d-%H%M%S")
        zip_filename = f"minify_debug_{timestamp}.zip"

        # (file, folder inside the archive): absolute paths would otherwise end up in the
        # zip, leaking the user name and producing a deep directory tree when extracted.
        entries = [
            (base.main_config_file_dir, "config"),
            (base.mods_config_dir, "config"),
        ]

        if os.path.exists(base.logs_dir):
            for file in os.listdir(base.logs_dir):
                entries.append((os.path.join(base.logs_dir, file), "logs"))

        with zipfile.ZipFile(zip_filename, "w", zipfile.ZIP_DEFLATED) as zipf:
            if base.is_win:
                zipf.writestr("diag.txt", build_diagnostics())
            for file_path, folder in entries:
                if not os.path.isfile(file_path):
                    continue
                try:
                    with open(file_path, "rb") as handle:
                        # `writestr` keeps the name as given, unlike `write`, which
                        # rewrites separators for the current platform.
                        zipf.writestr(f"{folder}/{os.path.basename(file_path)}", handle.read())
                except OSError:
                    continue

        if not base.HEADLESS:
            ui.alert("&heeeeeeeeeeeeeelp", zip_filename)
        else:
            output.add_text("&heeeeeeeeeeeeeelp", zip_filename)

        fs.open_thing(".")
