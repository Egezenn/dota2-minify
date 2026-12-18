"""Attach the Minify tab to the dashboard decompiled for this patch."""

import json
import xml.etree.ElementTree as ET
from pathlib import Path

import defusedxml.ElementTree as safe_xml
import requests
from core import base, constants, log, mods_shared
from patch import xml_utils

MENU = Path(__file__).parent
RELEASES_URL = f"https://api.github.com/repos/{base.OWNER}/{base.REPO}/releases"


def release_notes():
    """Bundle recent releases for clients where Panorama cannot reach GitHub."""
    try:
        response = requests.get(RELEASES_URL, params={"per_page": 8}, timeout=3)
        response.raise_for_status()
        notes = [
            {"tag_name": row["tag_name"], "published_at": row["published_at"][:10], "body": row.get("body") or ""}
            for row in response.json()
            if not row["draft"] and not row["prerelease"]
        ]
        if notes:
            return notes[:3]
    except (requests.RequestException, ValueError, KeyError, TypeError):
        pass

    return json.loads((MENU / "releases.json").read_text(encoding="utf-8"))


def write_menu_script():
    # Saved preferences can differ from the current patch, especially with --mods-string.
    names = [
        cfg.get("name") or folder
        for folder, cfg in mods_shared.active_mods.items()
        if mods_shared.is_user_mod(folder) and cfg.get("visual", True) and not folder.lower().endswith(".vpk")
    ]
    script = Path(constants.minify_dota_compile_input_path) / "panorama/scripts/minify_dashboard.js"
    source = script.read_text(encoding="utf-8")
    # Substitute from the bottom up so a mod name cannot be mistaken for a template marker.
    source = source.replace("/* MINIFY_RELEASES */ []", json.dumps(release_notes()), 1)
    source = source.replace("/* MINIFY_NAMES */ []", json.dumps(sorted(names, key=str.casefold)), 1)
    script.write_text(source, encoding="utf-8")


def main():
    layout = Path(base.build_dir) / "panorama/layout/dashboard.xml"
    try:
        tree = safe_xml.parse(layout)
        root = tree.getroot()
        if root.find(".//*[@id='TopBarMinify']") is not None:
            return

        arcade, tabs = xml_utils.find_with_parent_by_selector(root, "RadioButton#TopBarMods")
        pages, foreground = xml_utils.find_with_parent_by_selector(root, "PageManager#DashboardPages")
        if tabs is None or foreground is None or not arcade.get("group"):
            log.write_warning("Skipping Minify menu because the Dota dashboard navigation changed.")
            return

        # Share Arcade's radio group, but keep our page outside the engine-managed PageManager.
        tab, page = safe_xml.parse(MENU / "page.xml").getroot()
        tab.set("group", arcade.get("group"))
        tabs.insert(list(tabs).index(arcade) + 1, tab)
        foreground.insert(list(foreground).index(pages) + 1, page)
        xml_utils.ensure_unique_include(root, "styles", "file://{resources}/styles/minify_top_bar.css")
        xml_utils.ensure_unique_include(root, "scripts", "file://{resources}/scripts/minify_dashboard.js")

        write_menu_script()
        tree.write(layout, encoding="utf-8")
    except (OSError, ValueError, ET.ParseError) as error:
        log.write_warning(f"Skipping Minify menu: {error}")
