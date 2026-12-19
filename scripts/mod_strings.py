"""Sync mod description strings between the weblate branch and mod notes.

By default this script exports: Minify/mods/*/notes.md -> weblate:mod/<lang>.json.
Use -i to import: weblate:mod/<lang>.json -> Minify/mods/*/notes.md.
"""

import argparse
import json
import os
import re
import subprocess
import tempfile
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parent.parent
MODS_DIR = REPO_ROOT / "Minify" / "mods"
WEBLATE_REF = "weblate"
WEBLATE_DIR = "mod"
LANG_SECTION = re.compile(r"^<!--\s*lang:([^\s>]+)\s*-->\s*$", re.MULTILINE)


def git(*args: str, input: str | None = None, env: dict[str, str] | None = None) -> str:
    """Run a git command and return its stripped stdout."""
    result = subprocess.run(
        ["git", *args],
        input=input,
        capture_output=True,
        text=True,
        encoding="utf-8",
        check=True,
        env=env,
    )
    return result.stdout.strip()


def git_bytes(*args: str, input: bytes) -> str:
    """Run git with raw stdin bytes (avoids Windows newline translation)."""
    result = subprocess.run(["git", *args], input=input, capture_output=True, check=True)
    return result.stdout.decode().strip()


def language_order(languages: list[str]) -> list[str]:
    # Always put english first, then alphabetical for the rest
    return sorted(languages, key=lambda lang: (0 if lang == "en" else 1, lang))


def get_languages_from_weblate() -> list[str]:
    try:
        res = git("ls-tree", "--name-only", f"{WEBLATE_REF}:{WEBLATE_DIR}")
        return language_order([line[:-5] for line in res.splitlines() if line.strip().endswith(".json")])
    except Exception as e:
        print(f"Warning: Failed to discover languages from {WEBLATE_REF}:{WEBLATE_DIR}: {e}")
        return []


def get_json_from_weblate(lang: str) -> dict:
    try:
        return json.loads(git("show", f"{WEBLATE_REF}:{WEBLATE_DIR}/{lang}.json"))
    except Exception as e:
        print(f"Warning: Failed to read {WEBLATE_REF}:{WEBLATE_DIR}/{lang}.json: {e}")
        return {}


def is_git_ignored(path: Path) -> bool:
    """Return True if the path is ignored by git."""
    rel = path.relative_to(REPO_ROOT).as_posix()
    result = subprocess.run(
        ["git", "check-ignore", "-q", "--", rel],
        cwd=REPO_ROOT,
        capture_output=True,
    )
    return result.returncode == 0


def mod_dirs() -> list[Path]:
    if not MODS_DIR.is_dir():
        print(f"Warning: {MODS_DIR} not found. Check out the main branch first.")
        return []
    return sorted(path for path in MODS_DIR.iterdir() if path.is_dir() and not is_git_ignored(path))


def parse_language_sections(path: Path) -> dict[str, str]:
    """Read <!-- lang:xx --> sections from a mod's notes.md."""
    text = path.read_text(encoding="utf-8")
    markers = list(LANG_SECTION.finditer(text))
    sections: dict[str, str] = {}
    for index, marker in enumerate(markers):
        end = markers[index + 1].start() if index + 1 < len(markers) else len(text)
        body = text[marker.end() : end].strip()
        if body:
            sections[marker.group(1)] = body
    return sections


def import_strings() -> None:
    """Import weblate translations into Minify/mods/*/notes.md."""
    languages = get_languages_from_weblate()
    if not languages:
        print(f"No language files found in {WEBLATE_REF}:{WEBLATE_DIR}.")
        return

    all_locales = {}
    for lang in languages:
        data = get_json_from_weblate(lang)
        if data:
            all_locales[lang] = data
            print(f"Loaded {len(data)} translations for '{lang}'")

    if not all_locales:
        print(f"No localization data found from {WEBLATE_REF} branch.")
        return

    for mod_path in mod_dirs():
        sections = []
        for lang in languages:
            text = all_locales.get(lang, {}).get(mod_path.name)
            if text and text.strip():
                sections.append(f"<!-- lang:{lang} -->\n\n{text.strip()}")

        if sections:
            notes_file = mod_path / "notes.md"
            with open(notes_file, "w", encoding="utf-8", newline="\n") as f:
                f.write("\n\n".join(sections) + "\n")
            print(f"Updated {mod_path.name}/notes.md with {len(sections)} language(s)")


def write_weblate_branch(locales: dict[str, dict]) -> str:
    """Commit the given mod/<lang>.json files onto the weblate branch."""
    parent = git("rev-parse", "--verify", "refs/heads/weblate")

    with tempfile.TemporaryDirectory(prefix="mod_strings-") as tmp:
        env = dict(os.environ, GIT_INDEX_FILE=os.path.join(tmp, "index"))
        git("read-tree", "weblate", env=env)

        for lang, data in locales.items():
            payload = json.dumps(data, ensure_ascii=False, indent=2) + "\n"
            blob = git_bytes("hash-object", "-w", "--stdin", input=payload.encode("utf-8"))
            git(
                "update-index",
                "--add",
                "--cacheinfo",
                f"100644,{blob},{WEBLATE_DIR}/{lang}.json",
                env=env,
            )

        tree = git("write-tree", env=env)

    commit = git(
        "commit-tree",
        tree,
        "-p",
        parent,
        "-m",
        "Export mod strings from notes.md",
        input="",
    )
    git("update-ref", "refs/heads/weblate", commit, parent)
    return commit


def export_strings() -> None:
    """Export Minify/mods/*/notes.md into weblate:mod/<lang>.json."""
    existing_languages = get_languages_from_weblate()

    collected: dict[str, dict[str, str]] = {}
    for mod_path in mod_dirs():
        notes_file = mod_path / "notes.md"
        if not notes_file.is_file():
            continue
        for lang, text in parse_language_sections(notes_file).items():
            collected.setdefault(lang, {})[mod_path.name] = text

    if not collected:
        print("No <!-- lang:xx --> sections found in Minify/mods/*/notes.md.")
        return

    locales: dict[str, dict] = {}
    for lang in existing_languages:
        locales[lang] = get_json_from_weblate(lang)
    for lang, mod_texts in collected.items():
        locales.setdefault(lang, {}).update(mod_texts)

    locales = {lang: locales[lang] for lang in language_order(list(locales))}
    for lang in locales:
        print(f"Prepared {len(locales[lang])} strings for '{lang}'")

    commit = write_weblate_branch(locales)
    print(f"Exported {len(locales)} language(s) to {WEBLATE_REF}:{WEBLATE_DIR} ({commit[:7]})")


def main() -> None:
    parser = argparse.ArgumentParser(description="Sync mod description strings between weblate and Mod notes.")
    mode = parser.add_mutually_exclusive_group()
    mode.add_argument(
        "-i",
        "--import",
        dest="mode",
        action="store_const",
        const="import",
        help="import weblate:mod/<lang>.json into Minify/mods/*/notes.md",
    )
    mode.add_argument(
        "-o",
        "--export",
        dest="mode",
        action="store_const",
        const="export",
        help="export Minify/mods/*/notes.md into weblate:mod/<lang>.json (default)",
    )
    parser.set_defaults(mode="export")
    args = parser.parse_args()

    if args.mode == "import":
        import_strings()
    else:
        export_strings()


if __name__ == "__main__":
    main()
