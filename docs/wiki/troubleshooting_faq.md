## Safety

This project has been around since [2022](https://github.com/Egezenn/dota2-minify/commit/825ed37e6007577b98c3003fe0bdab6410ba87db) with thousands of downloads and users. While binaries are offered for ease of use, anyone can compile or [run it from source](development.md?id=running-from-source).

The only valid source to get the software is from [GitHub Releases](https://github.com/Egezenn/dota2-minify/releases/latest) or [the website](https://egezenn.github.io/dota2-minify). Releases are built via [GitHub Workflows](https://github.com/Egezenn/dota2-minify/blob/main/.github/workflows/release.yml) with no intervention, **we do not distribute elsewhere**.

No one has ever been banned for the use of these mods and alike. Minify strictly deals with VPK modifications and not hacking related concepts (memory/file manipulation).

### How

Minify utilizes Valve's approved methods for creating assets, as documented on the [official Valve Wiki](https://developer.valvesoftware.com/wiki/VPK). These are then enabled by a method that the game uses (low violence patches, voiceline localizations etc).

Historically Valve has only disabled assets from loading and some methods but have never punished modders using VPKs. The worst thing that can happen is a mod may stop working and that's it.

## Workshop Tools DLC

This allows Minify to create HUD/Interface mods, resource compilation while patching.

If you're seeing a mod that is grayed out, it requires this DLC.

### Downloading the DLC

> [!INFO]
> v2 has a popup for you to download the required toolset that's only ~70MB download, 250MB extracted. If installed, the DLC has priority.

- Right-click on Dota2 in Steam and click **Properties**.

![tools-instruction-1](../assets/tools-instruction-1.jpg)

- Select **Properties** > **DLC**.

> [!WARNING]
> On Linux, you need to force the use of `Proton Experimental` from `Compatibility` tab on properties panel and have `wine` package installed. Relaunch Steam to see the DLC.

![tools-instruction-2](../assets/tools-instruction-2.jpg)

- Install `Dota 2 Workshop Tools DLC`.
- Restart Minify.

> [!WARNING]
> If you've manually downloaded the DLC on Linux, you can extract the required tools when you launch Minify. You won't be able to queue without a `Steam Runtime`, so switching back is required.

## Crashes related to Source2Viewer-CLI/resourcecompiler

If you have older hardware, these dependencies may not be compatible. Below is a list of requirements for both, please do not open issues regarding these.

> [!WARNING]
> If you're using antivirus software, these may fail to download/unpack. Either add exclusions or download them manually.

### Source2Viewer-CLI

- **Generic**
  - x64 CPU with SSE2–SSE4.2 + POPCNT
- **Windows**
  - Windows 10 22H2 or Windows 11
- **Other**
  - Some additional libraries might be required for other platforms

### resourcecompiler

- **Windows**
  - DX11 compatible GPU with current drivers
  - 64-bit Windows
- **MacOS**
  - DXVK
- **Other**
  - Wine

## Updating

Updates are applied **in place**, like any other program update: your `config` (settings, enabled mods, Steam ID, ...), your `mods` folder (including mods you installed yourself and your edits to `Random Tweaks/styling.css`), your `logs` and `cache`, plus everything Minify downloaded (Source2Viewer-CLI, ripgrep and Workshop Tools) is kept.

- The launcher picks the package that matches your installation: `Minify-Setup-*.exe` for an installed copy, `Minify-Portable-*.exe` for the portable one and the `.zip` for Linux. Using the wrong one would install a second, empty copy next to the running one.
- Portable builds are meant to be disposable: every release installs into its own `Dota2-Minify-Portable-<version>` folder, so nothing is carried over. Copy `config` and `mods` across yourself if you want to keep your setup.
- Mods you added yourself are never touched by the update. Files that ship with a release (`manifest.json`, scripts, built-in styling) are refreshed, except `Random Tweaks/styling.css` which is meant to be edited by you.
- If an older version left a `mods_old_<timestamp>` folder behind, Minify offers to import it on the next start. Importing is non-destructive: a mod that already exists is kept as `mods/_legacy_backup/<timestamp>/<mod>` instead of being deleted. **Discard** only removes the mods the dialog lists; copies that collide with an already installed mod are parked in `_legacy_backup` as well, never deleted.
- Uninstalling asks whether to delete your mods, settings, logs and downloaded tools as well (**yes** is the default). Answering **No** keeps them for a future reinstall, including your edited `Random Tweaks/styling.css`, and including installations that were updated from a version which used to delete them on uninstall. An unattended uninstall (`/VERYSILENT`) cannot ask and removes them, like before.
- If an uninstall is interrupted after you picked **No**, the data is not lost: it sits in `{app}\.minify_kept_<timestamp>` next to the executable. A later update merges it back.

## Incompatibilities with other software

Minify doesn't touch internal engine files or do anything spooky. If there is an issue, bother them about it.

## Changing voiceline language

![language-voicelines](../assets/language-voicelines.jpg)

> [!INFO]
> If you're interested in having seperate UI/voice languages, you can use the [voiceover plugin](https://github.com/Egezenn/minify-voiceover). You'll have to provide login credentials for [DepotDownloader](https://github.com/SteamRE/DepotDownloader) to install the required depots.

## VAC dialog

Verify your files from Steam, this happens every so often randomly. Nothing to panic over.

## Things are broken!

Try repatching or uninstalling the mods.

If those don't work, try uninstalling with `Remove everything` option ticked. (it'll delete all the contents of `dota 2 beta/game/dota_<language>`!)

## Not working / Crashes

Make a bug report on [GitHub](https://github.com/Egezenn/dota2-minify/issues) or [Discord](https://discord.com/invite/9867CPv7cy) with `minify_debug_<timestamp>.zip` that's created on crashes or the contents of your `logs` folder.
