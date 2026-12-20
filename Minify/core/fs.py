"Filesystem access"

import os
import shlex
import shutil
import stat
import subprocess
import tarfile
import time
import zipfile
from typing import Optional

import requests

from core import base, log, output, utils


def open_thing(path: str, args: str = ""):
    "Opens files or directories in their regsitered applications"

    try:
        # If args are provided and target is executable, prefer launching directly
        if args:
            if base.is_win:
                os.startfile(path, arguments=args)
                return
            # POSIX: launch executable directly when possible
            if os.access(path, os.X_OK) and os.path.isfile(path):
                cmd = [path] + shlex.split(args)
                subprocess.Popen(cmd, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
                return
            # Non-executables with args: fall back to opening container directory
            path = os.path.dirname(path) or "."

        # No args path open
        if os.path.isdir(path):
            if base.is_win:
                os.startfile(path)
            elif base.is_mac:
                subprocess.run(["open", path])
            else:
                subprocess.run(["xdg-open", path])
        else:
            if base.is_win:
                os.startfile(path)
            elif base.is_mac:
                # Reveal the file in Finder to avoid missing-app association errors
                subprocess.run(["open", "-R", path])
            else:
                subprocess.run(["xdg-open", path])
    except FileNotFoundError:
        output.add_text("&open_thing_fail", path, msg_type="error")


def move_path(src: str, dst: str):
    "Superset of `shutil.move`, `os.rename` to handle permissions for moving and renaming."
    try:
        shutil.move(src, dst)
    except PermissionError:
        try:
            paths_to_chmod = []
            if os.path.exists(src):
                paths_to_chmod.append(src)
            if os.path.exists(dst):
                paths_to_chmod.append(dst)

            for path in paths_to_chmod:
                if os.path.isdir(path):
                    for root, _, filenames in os.walk(path):
                        current_dir_mode = os.stat(root).st_mode
                        os.chmod(root, current_dir_mode | stat.S_IWUSR)

                        for filename in filenames:
                            filepath = os.path.join(root, filename)
                            current_file_mode = os.stat(filepath).st_mode
                            os.chmod(filepath, current_file_mode | stat.S_IWUSR)
                else:
                    current_file_mode = os.stat(path).st_mode
                    os.chmod(path, current_file_mode | stat.S_IWUSR)

            return move_path(src, dst)
        except Exception:
            log.write_warning()
    except FileNotFoundError:
        print(f"Skipped move of: {src} (not found)")


def remove_path(*paths: str):
    "Superset of `shutil.rmtree` & `os.remove` to handle permissions. Takes in list of paths."
    try:
        for path in paths:
            try:
                if os.path.isdir(path):
                    shutil.rmtree(path)
                else:
                    os.remove(path)
            except FileNotFoundError:
                print(f"Skipped deletion of: {path}")

    except PermissionError:
        try:
            for path in paths:
                if os.path.isdir(path):
                    for root, _, filenames in os.walk(path):
                        current_dir_mode = os.stat(root).st_mode
                        os.chmod(root, current_dir_mode | stat.S_IWUSR)

                        for filename in filenames:
                            filepath = os.path.join(root, filename)
                            current_file_mode = os.stat(filepath).st_mode
                            os.chmod(filepath, current_file_mode | stat.S_IWUSR)
                else:
                    current_file_mode = os.stat(path).st_mode
                    os.chmod(path, current_file_mode | stat.S_IWUSR)

            return remove_path(*paths)
        except Exception:
            log.write_warning()


def create_dirs(*paths: str):
    """
    Recursively creates directories (like mkdir -p).
    Supports multiple arguments and avoids crashing on empty paths.
    """
    for path in paths:
        if path:
            os.makedirs(path, exist_ok=True)


def backup_directory(source: str, backup: str):
    """Copy entire contents of source into backup. No-op if backup already exists."""
    if os.path.exists(backup):
        return
    create_dirs(backup)
    for name in os.listdir(source):
        move_path(os.path.join(source, name), os.path.join(backup, name))


def restore_directory(source: str, backup: str) -> bool:
    """Restore contents from backup into source, then remove backup.

    Items are copied rather than moved: the backup stays complete until everything is
    back in place, so a retry (a mod uninstall can run more than once) restores the
    whole set again instead of deleting originals that an earlier attempt already
    moved out of the backup.
    """
    if not os.path.exists(backup):
        return False
    for name in os.listdir(source):
        remove_path(os.path.join(source, name))

    failed = 0
    for name in os.listdir(backup):
        original = os.path.join(backup, name)
        target = os.path.join(source, name)
        try:
            if os.path.isdir(original):
                shutil.copytree(original, target, dirs_exist_ok=True)
            else:
                shutil.copy2(original, target)
        except (OSError, shutil.Error):
            failed += 1
            log.write_warning(f"Could not restore {target}")

    if failed:
        log.write_warning(f"Kept {backup}: {failed} item(s) could not be restored")
        return False

    # Everything is back in place, so the backup is only in the way now. Rename it out of
    # the way *before* deleting: `remove_path` can fail half way and a partially deleted
    # backup must never be left where the next restore would pick it up.
    retired = f"{backup}.restored"
    try:
        os.rename(backup, retired)
    except OSError:
        log.write_warning(f"Restored {source} but could not retire {backup}")
        return False

    remove_path(retired)
    parent = os.path.dirname(backup)
    if os.path.exists(parent) and not os.listdir(parent):
        remove_path(parent)
    return True


def download_file(
    url: str,
    target_path: str,
    progress_tag: Optional[str] = None,
    name: Optional[str] = None,
    emit_progress: bool = True,
    task_id: Optional[str] = None,
    timeout: float = 30.0,
    retries: int = 1,
) -> bool:
    """
    Downloads a file from url to target_path using requests.
    The file is saved as target_path + ".part" initially, and renamed to target_path on success.
    Retries up to `retries` times on failure.
    Updates the UI progress_tag and emits download progress events if emit_progress is True.
    """
    file_name = name or os.path.basename(target_path)
    task_id = task_id or target_path

    for attempt in range(1, retries + 1):
        try:
            response = requests.get(url, stream=True, timeout=timeout)
            response.raise_for_status()
            total_size = int(response.headers.get("content-length", 0))
            # Compressed responses report the size of the encoded body, so the byte count
            # below cannot be compared against it.
            encoding_is_identity = (response.headers.get("content-encoding") or "identity").lower() == "identity"
            block_size = 8192
            downloaded = 0
            last_report_time = 0

            part_path = target_path + ".part"
            remove_path(part_path)

            if emit_progress:
                output.emit_download_progress(task_id, file_name, 0, total_size, "downloading")

            with open(part_path, "wb") as f:
                for chunk in response.iter_content(chunk_size=block_size):
                    if chunk:
                        f.write(chunk)
                        downloaded += len(chunk)
                        current_time = time.time()
                        if current_time - last_report_time >= 0.1:
                            if emit_progress:
                                output.emit_download_progress(task_id, file_name, downloaded, total_size, "downloading")
                            if progress_tag:
                                downloaded_mb = downloaded / (1024 * 1024)
                                total_size_mb = total_size / (1024 * 1024)
                                if total_size > 0:
                                    output.add_text(f"Downloading: {downloaded_mb:.2f}/{total_size_mb:.2f} MB")
                                else:
                                    output.add_text(f"Downloading: {downloaded_mb:.2f} MB")
                            last_report_time = current_time

            # A dropped connection can end the stream early without raising: treat a
            # short file as a failure so a truncated installer is never launched.
            if total_size and encoding_is_identity and downloaded < total_size:
                raise IOError(f"incomplete download: received {downloaded} of {total_size} bytes")

            if emit_progress:
                output.emit_download_progress(task_id, file_name, downloaded, total_size, "finished")
            if progress_tag:
                downloaded_mb = downloaded / (1024 * 1024)
                total_size_mb = total_size / (1024 * 1024)
                if total_size > 0:
                    output.add_text(f"Downloading: {downloaded_mb:.2f}/{total_size_mb:.2f} MB")
                else:
                    output.add_text(f"Downloading: {downloaded_mb:.2f} MB")

            remove_path(target_path)
            move_path(part_path, target_path)
            return os.path.exists(target_path)
        except Exception as e:
            err_msg = str(e)
            part_path = target_path + ".part"
            remove_path(part_path)
            if emit_progress:
                output.emit_download_progress(task_id, file_name, 0, 0, "error", error=err_msg)
            if attempt < retries:
                output.add_text(f"Download attempt {attempt}/{retries} failed for {target_path}: {e}", msg_type="error")
                time.sleep(1.0)
            else:
                output.add_text(
                    f"Failed to download {target_path} after {retries} attempts: {err_msg}", msg_type="error"
                )
                return False

    return False


def _is_safe_archive_member(base_dir: str, member_name: str) -> bool:
    """Returns False for archive entries that would end up outside `base_dir`."""
    try:
        target = os.path.abspath(os.path.join(base_dir, member_name))
        return os.path.commonpath([base_dir, target]) == base_dir
    except ValueError:
        # Absolute entry on another drive (Windows) or an unresolvable name.
        return False


def extract_archive(archive_path: str, extract_dir: str = ".", target_file: Optional[str] = None) -> bool:
    """
    Extracts an archive (zip or tar.gz).
    If target_file is provided, extracts only that file (or directory structure leading to it).
    """

    # Callers treat True as "the archive is fully on disk" (e.g. a plugin replaces the
    # installed mod with the extracted folder), so a partial extraction must not pass.
    skipped = 0
    try:
        if archive_path.endswith(".zip"):
            with zipfile.ZipFile(archive_path) as zip_ref:
                if target_file:
                    zip_ref.extract(target_file, path=extract_dir)
                else:
                    extract_dir_abs = os.path.abspath(extract_dir)
                    for member in zip_ref.infolist():
                        if not _is_safe_archive_member(extract_dir_abs, member.filename):
                            output.add_text(f"Skipped unsafe archive entry: {member.filename}", msg_type="warning")
                            skipped += 1
                            continue
                        zip_ref.extract(member, path=extract_dir)
        elif archive_path.endswith((".tar.gz", ".tgz")):
            with tarfile.open(archive_path, "r:gz") as tar:
                extract_dir_abs = os.path.abspath(extract_dir)
                safe_members = []
                for member in tar.getmembers():
                    if _is_safe_archive_member(extract_dir_abs, member.name):
                        safe_members.append(member)
                    else:
                        output.add_text(f"Skipped unsafe archive entry: {member.name}", msg_type="warning")
                        skipped += 1

                if target_file:
                    try:
                        member = tar.getmember(target_file)
                        if member in safe_members:
                            if hasattr(tarfile, "data_filter"):
                                tar.extract(member, path=extract_dir, filter="data")
                            else:
                                tar.extract(member, path=extract_dir)
                    except KeyError:
                        pass
                else:
                    if hasattr(tarfile, "data_filter"):
                        tar.extractall(path=extract_dir, members=safe_members, filter="data")
                    else:
                        tar.extractall(path=extract_dir, members=safe_members)
        else:
            output.add_text(f"Unsupported archive format: {archive_path}", msg_type="error")
            return False
        if skipped:
            output.add_text(f"Extraction incomplete: {skipped} archive entry/entries were refused", msg_type="error")
            return False
        return True
    except Exception as e:
        output.add_text(f"Extraction failed: {e}", msg_type="error")
        return False


def get_file_type(path: str) -> Optional[str]:
    """
    Identifies the file type. It first checks magic bytes (e.g., '.png', '.jpg', '.webm'),
    and falls back to extracting the extension from the first dot in the filename if no known magic bytes are found.
    """
    # can be extended by just handing it to a module
    with utils.try_pass():
        if not os.path.exists(path):
            return None

        with open(path, "rb") as f:
            header = f.read(16)

            # PNG: 89 50 4E 47 0D 0A 1A 0A
            if header.startswith(b"\x89PNG\r\n\x1a\n"):
                return ".png"

            # JPEG: FF D8 FF (Start of Image + specific marker)
            if header.startswith(b"\xff\xd8\xff"):
                return ".jpg"

            # WEBP: RIFF....WEBP
            if header.startswith(b"RIFF") and header[8:12] == b"WEBP":
                return ".webp"

            # WEBM/MKV: 1A 45 DF A3 (EBML)
            if header.startswith(b"\x1a\x45\xdf\xa3"):
                return ".webm"

            # MP4: ....ftyp
            if header[4:8] == b"ftyp":
                return ".mp4"

            # GIF
            if header.startswith(b"GIF87a") or header.startswith(b"GIF89a"):
                return ".gif"

    # Fallback: return extension from the first dot or the filename itself if no dot exists
    basename = os.path.basename(path)
    dot_index = basename.find(".")
    if dot_index != -1:
        return basename[dot_index:]

    return basename
