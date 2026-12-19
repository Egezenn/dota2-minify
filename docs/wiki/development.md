## Development Guide

Welcome to the `dota2-minify` development guide! We're excited to see what you'll build. This page will help you get your environment set up and introduce you to the core concepts of modding with Minify.

If you have any questions or just want to share your progress, join us on [Discord](https://discord.com/invite/9867CPv7cy), [Telegram](https://t.me/dota2minify), or [GitHub Discussions](https://github.com/Egezenn/dota2-minify/discussions)!

## Running from source

Prerequisites are `git`, `uv` and `npm`.

```shell
git clone https://github.com/Egezenn/dota2-minify --depth 1
cd dota2-minify
uv sync --extra linux # if on linux
npm --prefix Minify/ui/web install
npm --prefix Minify/ui/web run build
uv run Minify
```

## Creating mods

Minify has a programmatical approach to most modifications to keep everything minimal and simple. If there isn't a method available for your needs, you can always upload your mod files in `mods/<mod_name>/files` to be directly included into the pak minify is going to create or include a python script to accomodate specific behavior.

| Modifications to file                                                              | Refresh required for changes | Workshop requirement |
| ---------------------------------------------------------------------------------- | ---------------------------- | -------------------- |
| [`files`](development/mod-structure.md#filesfiles_uncompiled-directory)            | No                           | No                   |
| [`files_uncompiled`](development/mod-structure.md#filesfiles_uncompiled-directory) | No                           | Yes                  |
| [`manifest.json`](development/mod-structure.md#manifestjson)                       | Yes<sup>1</sup>              | -                    |
| [`notes.md`](development/mod-structure.md#notesmd)                                 | No                           | -                    |
| `preview.webp` \| `preview.gif` \|`preview.jpg` \| `preview.png`                   | Yes                          | -                    |
| [`blacklist.txt`](development/mod-structure.md#blacklisttxt)                       | No                           | No                   |
| [`replacer.json`](development/mod-structure.md#replacerjson)                       | No                           | No                   |
| [`remap.json`](development/mod-structure.md#remapjson)                             | No                           | Yes                  |
| [`script.py`](development/scripting.md#scriptpy-template)                          | No<sup>2</sup>               | No                   |
| [`styling.css`](development/ui-modding.md#stylingcss)                              | No                           | Yes                  |
| [`xml.json`](development/ui-modding.md#xmljson)                                    | No                           | Yes                  |
| `*.vpk`                                                                            | No                           | No                   |

<sup>1</sup>: The build engine pulls `always` and `dependencies` dynamically each time a patch is started. However, keys that define the mod's presence or configuration in the UI (like `order`, `visual`, and `settings` structure) are only loaded during the initial scan; changing these requires clicking **Refresh** in the Settings menu or restarting the application to re-render the components.  
<sup>2</sup>: Initial scripts (`script_initial.py`).

> [!INFO]
> You can find more info regarding Dota2 internals in here <https://dota-modding-community.github.io/dota2-docs>

### Distribution

You can open an issue for your [mod](https://github.com/Dota-Modding-Community/mod-template)/[plugin](https://github.com/Dota-Modding-Community/plugin-template)/theme to be included in [Community registry](https://github.com/Dota-Modding-Community/community).

### Mod files and explanations

For a detailed breakdown of modification types and how to use them, refer to the following sections:

- [Mod Structure](development/mod-structure.md)
- [Scripting](development/scripting.md)
- [UI Modding (Panorama)](development/ui-modding.md)
