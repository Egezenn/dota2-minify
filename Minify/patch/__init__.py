"The universe"

import os
import shutil
import subprocess
import time
from concurrent.futures import ThreadPoolExecutor
from typing import Optional

import jsonc
import psutil
import vpk

# isort: split

import conditions
import helper
from core import base, config, constants, fs, log, mods_shared, output, registry, steam

from patch import (
    blacklist,
    manifest_utils,
    util as patch_utils,
    remap_processor,
    replacer,
    styling,
    unins,
    validators,
    vpk_utils,
    xml_utils,
)

# Import patch.utils above before binding the package attribute to core.utils.
from core import utils

dota_version_changed = False


def patcher(number: int = 66, mods_string: Optional[str] = None):
    global dota_version_changed

    if conditions.is_dota_running("&close_dota_terminal", "warning"):
        return

    if not conditions.check_binaries():
        conditions.resolve_dependencies()
        if not conditions.check_binaries():
            output.add_text("&failure_terminal", msg_type="error")
            return

    try:
        mod_list = constants.mods_with_order
        explicit_mods = None
        explicit_mods_set = set()

        if mods_string is not None:
            requested_mods = patch_utils.parse_mods_string(mods_string)
            if not requested_mods:
                output.add_text("No mods specified in --mods-string.", msg_type="error")
                return

            explicit_mods, missing_mods = patch_utils.select_mods(requested_mods, constants.mods_with_order)
            if missing_mods:
                output.add_text(f"Unknown mod(s) in --mods-string: {', '.join(missing_mods)}", msg_type="error")
                return

            explicit_mods_set = set(explicit_mods)
            # Include the built-in dashboard even for a one-off CLI selection.
            if mods_shared.HOME_MENU in constants.mods_with_order:
                explicit_mods_set.add(mods_shared.HOME_MENU)
            mod_list = [mod for mod in constants.mods_with_order if mod in explicit_mods_set]
        else:
            mods_shared.enforce_locale_mod_states()

        script_mods = explicit_mods_set if explicit_mods is not None else None

        for item in os.listdir(base.logs_dir):
            fs.remove_path(os.path.join(base.logs_dir, item))

        fs.create_dirs(
            base.cache_dir,
            base.build_dir,
            base.replace_dir,
            base.merge_dir,
            constants.minify_dota_compile_input_path,
            constants.minify_dota_tools_required_path,
        )

        blank_file_extensions = helper.get_blank_file_extensions()  # list of extensions in bin/blank-files

        current_dota_version = ""
        if os.path.exists(constants.dota_steam_inf_path):
            with utils.open_utf8(constants.dota_steam_inf_path) as f:
                current_dota_version = f.read()

        cached_dota_version = ""
        if os.path.exists(base.dota_steam_inf_cache):
            with utils.open_utf8(base.dota_steam_inf_cache) as f:
                cached_dota_version = f.read()

        dota_version_changed = current_dota_version != cached_dota_version

        if dota_version_changed and current_dota_version:
            with utils.open_utf8(base.dota_steam_inf_cache, "w") as f:
                f.write(current_dota_version)

        dota_pak_contents = vpk.open(constants.dota_game_pak_path)
        dota_extracts = []
        core_extracts = []

        if conditions.workshop_installed:
            styling_dictionary = {}
            xml_modifications = {}
        replacer_source_extracts = []
        replacer_targets = []

        if explicit_mods is None:
            dependency_checkbox_states = [mods_shared.get_state(cb) for cb in mods_shared.mods_with_order]
            dependencies_resolved = False

            while not dependencies_resolved:
                for dependency_dict in constants.mod_dependencies_list:
                    for dependant, dependencies in dependency_dict.items():
                        if mods_shared.get_state(dependant):
                            for dependency in dependencies:
                                try:
                                    if not conditions.workshop_installed:
                                        workshop = False
                                        for method_path in conditions.workshop_required_methods:
                                            if os.path.exists(os.path.join(base.mods_dir, dependency, method_path)):
                                                workshop = True
                                                break
                                        if workshop:
                                            mods_shared.set_state(dependency, False)
                                        else:
                                            mods_shared.set_state(dependency, True)
                                    else:
                                        mods_shared.set_state(dependency, True)
                                except Exception:
                                    log.write_warning(
                                        f"Mod dependency {dependency} couldn't be resolved, might be that the mod doesn't exist."
                                    )
                new_states = [mods_shared.get_state(cb) for cb in mods_shared.mods_with_order]
                if sum(dependency_checkbox_states) == sum(new_states):
                    dependencies_resolved = True
                dependency_checkbox_states = new_states

        def is_mod_active(mod_name, always=False):
            if explicit_mods is not None:
                return mod_name in explicit_mods_set
            return always or mods_shared.get_state(mod_name)

        conflicts_found = {}
        for conflict_dict in constants.mod_conflicts_list:
            for conflict_mod, conflicts in conflict_dict.items():
                if conflict_mod in mod_list and is_mod_active(conflict_mod):
                    active_conflicts = []
                    for conflicting_mod in conflicts:
                        if conflicting_mod in mod_list and is_mod_active(conflicting_mod):
                            active_conflicts.append(conflicting_mod)
                    if active_conflicts:
                        conflicts_found[conflict_mod] = active_conflicts

        if conflicts_found:
            output.add_text("&conflicts_detected", msg_type="error")
            for conflict_mod, active_conflicts in conflicts_found.items():
                output.add_text(f"{conflict_mod} -> {', '.join(active_conflicts)}", msg_type="error")
            return
        # ---------------------------------- PRE-BUILD ------------------------------- #
        # ------------------------- Dump Base VPK Mods (Layer 1) --------------------- #
        # ---------------------------------------------------------------------------- #
        vpk_mods_to_merge = []
        for mod_name in mod_list:
            if mod_name.endswith(".vpk") and is_mod_active(mod_name):
                vpk_mods_to_merge.append(mod_name)

        if vpk_mods_to_merge:
            output.add_text("&merging_vpks")
            for mod_name in vpk_mods_to_merge:
                mod_path = os.path.join(base.mods_dir, mod_name)
                try:
                    mod_vpk = vpk.open(mod_path)
                    vpk_utils.dump(mod_vpk, constants.minify_dota_compile_output_path, check_exists=True)
                    output.add_text("&merged_mod", mod_name, indent=True)
                except Exception:
                    log.write_warning("&failed_merge_mod", mod_name)

        for plugin in registry.get_plugins():
            if hasattr(plugin, "on_pre_build"):
                plugin.on_pre_build(mod_list)

        game_contents_file_init = False
        mods_shared.active_mods.clear()
        for folder in mod_list:
            mod_path = os.path.join(base.mods_dir, folder)
            mod_cfg = manifest_utils.get_mod(mod_path)
            always = mod_cfg.get("always", False)

            # ---------------------------------- STEP 1 ---------------------------------- #
            # ---------------- Colect mod data and extract necessary files --------------- #
            # ---------------------------------------------------------------------------- #
            try:
                if is_mod_active(folder, always):
                    blacklist_txt = os.path.join(mod_path, "blacklist.txt")
                    if conditions.workshop_installed:
                        styling_css = os.path.join(mod_path, "styling.css")
                        xml_file = os.path.join(mod_path, "xml.json")
                        files_uncompiled_dir = os.path.join(mod_path, "files_uncompiled")
                        remap_file = os.path.join(mod_path, "remap.json")
                    script_file = os.path.join(mod_path, "script.py")
                    replacer_file = os.path.join(mod_path, "replacer.json")
                    files_dir = os.path.join(mod_path, "files")

                    helper.exec_script(script_file, folder, "loop")
                    output.add_text("&installing_terminal", folder)
                    if conditions.workshop_installed:
                        if os.path.exists(files_uncompiled_dir):
                            shutil.copytree(
                                files_uncompiled_dir,
                                constants.minify_dota_compile_input_path,
                                dirs_exist_ok=True,
                            )
                    if os.path.exists(files_dir):
                        shutil.copytree(
                            files_dir,
                            constants.minify_dota_compile_output_path,
                            dirs_exist_ok=True,
                        )

                    if conditions.workshop_installed and xml_file and os.path.exists(xml_file):
                        with utils.open_utf8(xml_file) as file:
                            mod_xml = jsonc.load(file)
                        effective_settings = manifest_utils.get_effective_settings(mod_cfg, config.get_mod(folder))
                        processed_xml = xml_utils.process_mod_xml(mod_xml, effective_settings)
                        for path, mods in processed_xml.items():
                            xml_modifications.setdefault(path, []).extend(mods)

                    if not game_contents_file_init:
                        gamepakcontents_path = base.gamepakcontents_file_dir
                        if dota_version_changed or not os.path.exists(gamepakcontents_path):
                            with utils.open_utf8(gamepakcontents_path, "w") as file:
                                for filepath in dota_pak_contents:
                                    file.write(filepath + "\n")
                        game_contents_file_init = True

                    # ------------------------------- blacklist.txt ------------------------------ #
                    if os.path.exists(blacklist_txt):
                        blacklist.process(
                            blacklist_txt,
                            folder,
                            blank_file_extensions,
                            mod_cfg=mod_cfg,
                            mod_settings=config.get_mod(folder),
                        )

                    # --------------------------------- styling.css --------------------------------- #
                    if conditions.workshop_installed and os.path.exists(styling_css):
                        styling.parse_styling_file(
                            styling_css,
                            mod_cfg,
                            folder,
                            config.get_mod(folder),
                            styling_dictionary,
                            core_extracts,
                            dota_extracts,
                        )

                    # --------------------------------- replacer.csv --------------------------------- #
                    replacer.process(
                        replacer_file,
                        folder,
                        replacer_source_extracts,
                        replacer_targets,
                        mod_cfg=mod_cfg,
                        mod_settings=config.get_mod(folder),
                    )

                    # ---------------------------------- remap.json --------------------------------- #
                    if conditions.workshop_installed and os.path.exists(remap_file):
                        remap_processor.process(
                            remap_file,
                            folder,
                            dota_pak_contents,
                            mod_cfg=mod_cfg,
                            mod_settings=config.get_mod(folder),
                        )

                    mods_shared.active_mods[folder] = mod_cfg

            except Exception:
                log.write_warning()

            # Extract XMLs to be modified (assume they are in game VPK)
            if conditions.workshop_installed:
                for path in xml_modifications.keys():
                    compiled = path.replace(".xml", ".vxml_c")
                    dota_extracts.append(compiled)

        if conditions.workshop_installed:
            core_extracts = list(set(core_extracts))
            dota_extracts = list(set(dota_extracts))
            # ---------------------------------- STEP 2 ---------------------------------- #
            # ------------------- Decompile all files to "build" folder ------------------ #
            # ---------------------------------------------------------------------------- #
            output.add_text("&decompiling_terminal")

            with open(base.log_s2v, "wb") as file:
                for pak_path, extracts in (
                    (constants.dota_core_pak_path, core_extracts),
                    (constants.dota_game_pak_path, dota_extracts),
                ):
                    if not extracts:
                        continue
                    res = subprocess.run(
                        [
                            constants.s2v_exec_path,
                            "--input",
                            pak_path,
                            "--vpk_decompile",
                            "--vpk_filepath",
                            ",".join(extracts),
                            "--output",
                            base.build_dir,
                        ],
                        stdout=subprocess.PIPE,
                        stderr=subprocess.STDOUT,
                        creationflags=subprocess.CREATE_NO_WINDOW if base.is_win else 0,
                    )
                    file.write(res.stdout)
                    validators.source2viewer(res.returncode, res.stdout)

            with ThreadPoolExecutor() as executor:
                xml_mod_args = [(os.path.join(base.build_dir, path), mods) for path, mods in xml_modifications.items()]
                executor.map(lambda p: xml_utils.apply_modifications(*p), xml_mod_args)
            helper.bulk_exec_script("after_decompile", mods=script_mods)
            # ---------------------------------- STEP 3 ---------------------------------- #
            # ---------------------------- CSS resourcecompile --------------------------- #
            # ---------------------------------------------------------------------------- #
            output.add_text("&compiling_resource_terminal")
            styles_by_file = {}
            for path, style in styling_dictionary.values():
                sanitized_path = path[1:] if path.startswith("!") else path
                css_file_path = os.path.join(base.build_dir, f"{sanitized_path}.css")
                if css_file_path not in styles_by_file:
                    styles_by_file[css_file_path] = []
                styles_by_file[css_file_path].append(style)

            with ThreadPoolExecutor() as executor:
                executor.map(styling.apply_styles_to_file, styles_by_file.items())

            shutil.copytree(
                base.build_dir,
                constants.minify_dota_compile_input_path,
                dirs_exist_ok=True,
            )

            helper.compile()
        helper.bulk_exec_script("after_recompile", mods=script_mods)

        if replacer_source_extracts:
            vpk_utils.extract(dota_pak_contents, replacer_source_extracts, base.replace_dir)
            with ThreadPoolExecutor() as executor:
                executor.map(replacer.process_replacer, replacer_targets)

        # ---------------------------------- STEP 4 ---------------------------------- #
        # ------------------------ Run Plugin Override Hooks ------------------------- #
        # ---------------------------------------------------------------------------- #
        for plugin in registry.get_plugins():
            if hasattr(plugin, "on_post_build"):
                plugin.on_post_build(mod_list)

        # ---------------------------------- STEP 5 ---------------------------------- #
        # -------- Create VPK from game folder and save into Minify directory -------- #
        # ---------------------------------------------------------------------------- #

        if explicit_mods is None:
            vpk_utils.dump_metadata(constants.minify_dota_compile_output_path)

        fs.create_dirs(helper.output_path)
        output.add_text("&compiling_terminal")
        vpk_utils.pack(
            constants.minify_dota_compile_output_path,
            os.path.join(helper.output_path, f"pak{number:02d}_dir.vpk"),
            chunk_size=None if config.get("non_chunked_vpk") else vpk_utils.DEFAULT_VPK_CHUNK_SIZE,
        )

        # ---------------------------------- STEP 7 ---------------------------------- #
        # -------------------------- Clean paths and inform -------------------------- #
        # ---------------------------------------------------------------------------- #

        fs.remove_path(
            constants.minify_dota_compile_input_path,
            constants.minify_dota_compile_output_path,
            base.build_dir,
            base.replace_dir,
            base.merge_dir,
        )

        # handle language option automatically
        if config.get("fix_options"):
            steam.fix_boot_language()
            launch_needs_fix = bool(steam.fix_launch_options(check_only=True))
            prelaunch_needs_fix = bool(steam.add_prelaunch_to_launch_options(check_only=True))

            if launch_needs_fix or prelaunch_needs_fix:
                steam_name = os.path.basename(steam.steam_executable_path)
                steam_running = any(p.info.get("name") == steam_name for p in psutil.process_iter(attrs=["name"]))

                if steam_running:
                    if base.is_win:
                        fs.open_thing(steam.steam_executable_path, "-exitsteam")
                    else:
                        subprocess.Popen(
                            ["bash", "-c", "steam -exitsteam"],
                            stdout=subprocess.DEVNULL,
                            stderr=subprocess.DEVNULL,
                        )

                    steam_close_retries = 0
                    while any(p.info.get("name") == steam_name for p in psutil.process_iter(attrs=["name"])):
                        if steam_close_retries >= 3:
                            output.add_text("&failed_steam_close", 3, msg_type="error", indent=True)
                            break
                        output.add_text("&waiting_steam_to_close", indent=True)
                        time.sleep(2)
                        steam_close_retries += 1
                    time.sleep(1)

                launch_fixed = bool(steam.fix_launch_options())
                prelaunch_added = steam.add_prelaunch_to_launch_options()

                if steam_running and (launch_fixed or prelaunch_added or steam_close_retries < 3):
                    if base.is_win:
                        fs.open_thing(steam.steam_executable_path)
                    else:
                        subprocess.Popen(
                            ["bash", "-c", "steam"],
                            stdout=subprocess.DEVNULL,
                            stderr=subprocess.DEVNULL,
                        )

        helper.bulk_exec_script("after_patch", False, mods=script_mods)

        output.add_separator()
        output.add_text("&success_terminal", msg_type="success")
        output.add_text("&launch_option", config.get_locale(), msg_type="warning")

        if os.path.exists(base.log_warnings) and os.path.getsize(base.log_warnings) != 0:
            output.add_text("&minify_encountered_errors_terminal", msg_type="warning")

    except Exception:
        log.write_crashlog()

        output.add_separator()
        output.add_text("&failure_terminal", msg_type="error")
        output.add_text("&check_logs_terminal", msg_type="warning")
