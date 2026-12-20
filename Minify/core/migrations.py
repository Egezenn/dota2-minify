import os
import re
import shutil
import subprocess

from core import base, config, fs, log, mods_shared, output


class Migrations:
    def __init__(self):
        self._migrate_locale_config()
        self._migrate_removed_post_patch_settings()
        self._rename_file_in_mods("modcfg.json", "manifest.json")
        self._rename_file_in_mods("xml_mod.json", "xml.json")
        self._migrate_rescomproot_and_bin()
        self._migrate_stale_rescomproot()
        self._migrate_legacy_paks()
        self._migrate_flatten_d2pfx_manifests()
        self._migrate_outdated_s2v()

    def _migrate_removed_post_patch_settings(self):
        data = config.read_json_file(base.main_config_file_dir)
        if not isinstance(data, dict):
            return
        removed = {"launch_dota_after_patch", "kill_self_after_patch"} & data.keys()
        if not removed:
            return

        for key in removed:
            data.pop(key)
        config.write_json_file(base.main_config_file_dir, data)
        output.add_text("Removed obsolete post-patch settings from configuration")

    def _migrate_locale_config(self):
        locale = config.get("output_locale")
        path = config.get("output_path")
        ui_locale = config.get("locale", "en")

        if isinstance(ui_locale, str) and any(c.isupper() for c in ui_locale):
            config.set("locale", "en")
            log.write_warning(f"Migrated capitalized locale '{ui_locale}' to 'en'")

        changed = False

        if locale == "minify":
            config.set("output_locale", "english")
            changed = True

        if path and "dota_minify" in path:
            config.set("output_path", path.replace("dota_minify", "dota_dutch"))
            changed = True

        if changed:
            log.write_warning("Migrated legacy 'minify' locale to 'english' (dutch fallback)")

    def _rename_file_in_mods(self, src_name, dest_name):
        if not os.path.exists(base.mods_dir):
            return

        for mod in os.listdir(base.mods_dir):
            mod_path = os.path.join(base.mods_dir, mod)
            if not os.path.isdir(mod_path) or mods_shared.is_ignored_folder(mod):
                continue

            src = os.path.join(mod_path, src_name)
            dest = os.path.join(mod_path, dest_name)

            if os.path.exists(src):
                if not os.path.exists(dest):
                    try:
                        fs.move_path(src, dest)
                        output.add_text(f"Migrated {src_name} to {dest_name} in {mod}")
                    except Exception as e:
                        log.write_warning(f"Failed to migrate {src_name} to {dest_name} in {mod}: {e}")
                else:
                    try:
                        fs.remove_path(src)
                        output.add_text(f"Removed redundant {src_name} in {mod} since {dest_name} exists")
                    except Exception as e:
                        log.write_warning(f"Failed to remove redundant {src_name} in {mod}: {e}")

    def _migrate_rescomproot_and_bin(self):
        if not base.FROZEN:
            return
        legacy_bin = "bin"
        legacy_rescomp = os.path.join(legacy_bin, "rescomproot")
        target_rescomp = os.path.abspath(base.rescomp_override_dir)

        if not os.path.exists(legacy_rescomp):
            alt_rescomp = os.path.join(base.base_dir, "bin", "rescomproot")
            if os.path.exists(alt_rescomp):
                legacy_rescomp = alt_rescomp
                legacy_bin = os.path.join(base.base_dir, "bin")

        if os.path.exists(legacy_rescomp):
            if not os.path.exists(target_rescomp):
                try:
                    fs.create_dirs(os.path.dirname(target_rescomp))
                    fs.move_path(legacy_rescomp, target_rescomp)
                    output.add_text("Migrated rescomproot to config/")
                except Exception as e:
                    log.write_warning(f"Failed to migrate rescomproot: {e}")
            else:
                try:
                    fs.remove_path(legacy_rescomp)
                    output.add_text("Removed redundant bin/rescomproot since config/rescomproot exists")
                except Exception as e:
                    log.write_warning(f"Failed to remove redundant bin/rescomproot: {e}")

            # Delete the bin directory when rescomproot migration occurs
            if os.path.exists(legacy_bin):
                try:
                    fs.remove_path(legacy_bin)
                    output.add_text(f"Removed legacy {legacy_bin} folder")
                except Exception as e:
                    log.write_warning(f"Failed to remove legacy {legacy_bin} folder: {e}")

    def _migrate_stale_rescomproot(self):
        smartprops_path = os.path.join(base.rescomp_override_dir, "game", "bin", "win64", "smartprops.dll")
        if not os.path.exists(base.rescomp_override_dir) or os.path.exists(smartprops_path):
            return

        from core import constants, utils

        states = utils.read_states()
        if states.get("stale_rescomproot_migrated"):
            return

        # Re-extracting is only possible while the Workshop Tools sources are present.
        # Deleting the old installation first would leave the user with nothing at all.
        if not all(os.path.exists(path) for path in constants.dota_tools_paths):
            log.write_warning(
                "Kept outdated Workshop Tools installation: their source files are missing, "
                "so they cannot be re-extracted automatically"
            )
            return

        import helper

        output.add_text("Replacing outdated Workshop Tools installation (missing smartprops.dll)")
        try:
            extracted = helper.extract_workshop_tools()
        except Exception as e:
            log.write_warning(f"Failed to re-extract Workshop Tools: {e}")
            return
        if not extracted:
            # The helper may already have removed the old installation, so do not claim it
            # was kept; leaving the marker unset retries the extraction on the next start.
            log.write_warning("Workshop Tools re-extraction did not complete; it will be retried on the next start")
            return

        constants.recalc_rescomp_dirs()
        utils.write_states("stale_rescomproot_migrated", True)

    def _migrate_legacy_paks(self):
        from patch import vpk_utils

        from core import constants, utils

        states = utils.read_states()
        if states.get("legacy_paks_migrated"):
            return

        target_dir = config.get("output_path", constants.minify_default_dota_pak_output_path)

        if os.path.isdir(target_dir):
            for item in ("pak65_dir.vpk", "pak67_dir.vpk"):
                pak_path = os.path.join(target_dir, item)
                if os.path.isfile(pak_path) and vpk_utils.is_minify_pak(pak_path):
                    try:
                        fs.remove_path(pak_path)
                        output.add_text(f"Migrated and removed legacy Minify pak: {pak_path}")
                    except Exception as e:
                        log.write_warning(f"Failed to remove legacy pak {pak_path}: {e}")

        utils.write_states("legacy_paks_migrated", True)

    def _migrate_flatten_d2pfx_manifests(self):
        if not os.path.exists(base.mods_dir):
            return

        for mod in os.listdir(base.mods_dir):
            mod_path = os.path.join(base.mods_dir, mod)
            if not os.path.isdir(mod_path) or mods_shared.is_ignored_folder(mod):
                continue

            manifest_path = os.path.join(mod_path, "manifest.json")
            if not os.path.isfile(manifest_path):
                continue

            try:
                manifest = config.read_json_file(manifest_path)
                if not isinstance(manifest, dict):
                    continue

                browser_info = manifest.get("browser")
                if not isinstance(browser_info, dict):
                    continue

                if browser_info.get("browser") != "d2pfx":
                    continue

                raw_tags = browser_info.get("tags")
                if isinstance(raw_tags, dict):
                    tags = [k for k, v in raw_tags.items() if v]
                elif isinstance(raw_tags, list):
                    tags = raw_tags
                elif raw_tags is None:
                    tags = []
                else:
                    tags = [str(raw_tags)]

                new_manifest = {
                    "browser": "d2pfx",
                    "name": browser_info.get("name"),
                    "category": browser_info.get("category"),
                    "author": browser_info.get("author"),
                    "sender": browser_info.get("sender"),
                    "links": browser_info.get("links", []),
                    "tags": tags,
                    "version": browser_info.get("version"),
                    "label": browser_info.get("label"),
                }

                for k, v in browser_info.items():
                    if k not in new_manifest:
                        new_manifest[k] = v

                for k, v in manifest.items():
                    if k != "browser" and k not in new_manifest:
                        new_manifest[k] = v

                config.write_json_file(manifest_path, new_manifest)
                output.add_text(f"Flattened d2pfx manifest in {mod}")
            except Exception as e:
                log.write_warning(f"Failed to flatten d2pfx manifest in {mod}: {e}")

    def _migrate_outdated_s2v(self):
        """Remove outdated Source2Viewer-CLI so the correct version gets re-downloaded."""
        from core import constants

        s2v_path = shutil.which(constants.s2v_executable)
        if not s2v_path:
            candidate = constants.s2v_executable
            if not os.path.isabs(candidate):
                candidate = os.path.join(base.base_dir, candidate)
            if os.path.isfile(candidate):
                s2v_path = candidate

        if not s2v_path or not os.path.isfile(s2v_path):
            return

        try:
            res = subprocess.run(
                [s2v_path, "--version"],
                capture_output=True,
                text=True,
                timeout=10,
                creationflags=subprocess.CREATE_NO_WINDOW if base.is_win else 0,
            )
            version_output = (res.stdout or "") + (res.stderr or "")
            match = re.search(r"Version:\s*(\d+)\.(\d+)(?:\.(\d+))?", version_output)
            if not match:
                return

            major, minor, patch = (int(g) if g else 0 for g in match.groups())
            version = (major, minor, patch)
            # Minimum required: 21.1.7798 (the first version that reads the new KV3 types)
            if version >= (21, 1, 7798):
                return

            fs.remove_path(s2v_path)
            output.add_text(f"Removed outdated Source2Viewer-CLI {major}.{minor}.{patch}; it will be re-downloaded")
        except Exception as e:
            log.write_warning(f"Failed to check Source2Viewer-CLI version: {e}")


Migrations()
