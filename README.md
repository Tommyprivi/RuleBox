<p align="center">
  <img src="assets/rulebox-128.png" width="72" alt="">
</p>

<h1 align="center">RuleBox</h1>

<p align="center">
  The free, open-source, cross-platform alternative to Hazel.<br>
  Rule-based file organization for Windows, macOS and Linux.
</p>

<p align="center">
  <a href="https://github.com/Tommyprivi/RuleBox/releases/latest"><img src="https://img.shields.io/github/v/release/Tommyprivi/RuleBox?label=release&color=6366F1" alt="Latest release"></a>
  <a href="https://github.com/Tommyprivi/RuleBox/actions/workflows/build.yml"><img src="https://img.shields.io/github/actions/workflow/status/Tommyprivi/RuleBox/build.yml?branch=main&label=build" alt="Build status"></a>
  <img src="https://img.shields.io/badge/platform-Windows%20%7C%20macOS%20%7C%20Linux-lightgrey" alt="Platforms">
  <a href="LICENSE"><img src="https://img.shields.io/badge/license-MIT-blue" alt="MIT License"></a>
</p>

<p align="center">
  <img src="docs/screenshots/hero.png" width="860" alt="RuleBox rules list">
</p>

RuleBox watches the folders you choose and applies simple *if/then* rules to every new file: move, copy, rename, extract, or send to the Trash. It runs in the system tray, works fully offline, and every action can be undone.

## Features

- **Rules without scripting.** Match on extension, name (contains, starts/ends with, regex), file kind, size, created or modified date.
- **Content and metadata matching.** Search the text of PDF, DOCX, ODT and plain-text files; match photos by EXIF camera model or date taken. Everything is parsed locally.
- **Chained actions.** Run several steps in order, e.g. *extract ZIP → move contents → trash the archive*.
- **Dynamic paths.** Tokens such as `{Year}`, `{Month}`, `{Ext}` and `{ParentFolder}` build destination folders on the fly; missing folders are created.
- **Dry run.** *Test rule* lists what would happen to each file without touching anything.
- **Undo.** Every operation is recorded in the Activity Log and can be reverted, including files sent to the Trash. Existing files are never overwritten.
- **Magic Drop Zone.** A small always-on-top window (default shortcut <kbd>Ctrl</kbd>+<kbd>Alt</kbd>+<kbd>Space</kbd>) that sorts whatever you drop on it.
- **Rule Recipes.** Import and export rule sets as JSON. Three packs are built in.

<table>
  <tr>
    <td width="62%"><img src="docs/screenshots/rule-editor.png" alt="Rule editor"></td>
    <td><img src="docs/screenshots/drop-zone.png" alt="Magic Drop Zone"></td>
  </tr>
  <tr>
    <td align="center"><sub>Rule editor with live preview</sub></td>
    <td align="center"><sub>Magic Drop Zone</sub></td>
  </tr>
</table>

<p align="center">
  <img src="docs/screenshots/activity-log.png" width="860" alt="Activity Log with undo">
</p>

## Download

Pre-built binaries are attached to every [GitHub Release](https://github.com/Tommyprivi/RuleBox/releases/latest). No Python installation is required.

| Platform | File | Notes |
|---|---|---|
| Windows 10/11 | `RuleBox-<version>-Windows-Setup.exe` | Per-user install, no admin rights needed |
| Windows 10/11 | `RuleBox-<version>-Windows-Portable.exe` | Single executable, nothing installed |
| macOS 13+ (Apple Silicon) | `RuleBox-<version>-macOS-arm64.dmg` | Drag to Applications |
| macOS 13+ (Intel) | `RuleBox-<version>-macOS-x86_64.dmg` | Drag to Applications |
| Linux x86_64 | `RuleBox-<version>-x86_64.AppImage` | `chmod +x` and run (glibc 2.35+, e.g. Ubuntu 22.04) |
| Debian / Ubuntu | `rulebox_<version>_amd64.deb` | `sudo apt install ./rulebox_*.deb` |

Binaries are not code-signed. On Windows, choose *More info → Run anyway* if SmartScreen appears. On macOS, right-click the app and choose *Open* the first time; the global shortcut needs *System Settings → Privacy & Security → Accessibility*. SHA-256 checksums are published with each release.

## Tokens

| Token | Example | Token | Example |
|---|---|---|---|
| `{Year}` | `2026` | `{Ext}` | `pdf` |
| `{Month}` | `December` | `{ParentFolder}` | `Downloads` |
| `{month}` | `12` | `{original_name}` | `IMG_0042` |
| `{day}` | `06` | `{camera}` | `iPhone 15 Pro` |
| `{date}` | `2026-12-06` | `{kind}` | `Document` |

Date tokens use the photo's *date taken* when available, otherwise the file's modification date. `Photos/{Year}/{Month}` resolves to `Photos/2026/December`. Relative destinations are created inside the watched folder.

## Rule Recipes

A recipe is a JSON file containing one or more rules. Export from **Rules → Share → Export all rules**, import with **Rules → Share → Import recipe**. Imported rules are disabled until you enable them, and recipes that point outside the watched folder are rejected.

| Built-in pack | Contents |
|---|---|
| Student Pack | Lecture slides, assignments, research papers, course ZIPs, screenshots |
| Developer Pack | GitHub source archives, installers, datasets, code snippets, fonts, stale installers |
| Photo Organizer | Photos by date taken, RAW files, iPhone shots, screenshots, videos |

```json
{
  "format": "rulebox-recipe",
  "version": 1,
  "name": "Invoices",
  "description": "File invoices by year and month.",
  "rules": [
    {
      "name": "Invoices by content",
      "match": "all",
      "conditions": [
        { "field": "extension", "operator": "is", "value": "pdf" },
        { "field": "content", "operator": "contains", "value": "invoice" }
      ],
      "actions": [
        { "type": "rename", "pattern": "{date} {original_name}" },
        { "type": "move", "folder": "Documents/Invoices/{Year}/{Month}" }
      ]
    }
  ]
}
```

Additional recipes are welcome in [`rulebox/recipes/`](rulebox/recipes).

## Building from source

Requires Python 3.10 or newer.

```sh
git clone https://github.com/Tommyprivi/RuleBox.git
cd RuleBox
python -m venv .venv
source .venv/bin/activate        # Windows: .venv\Scripts\activate
pip install -r requirements-dev.txt
python main.py
```

| Target | Command | Output (`release/`) |
|---|---|---|
| Windows | `build.bat` | Installer and portable `.exe` (installer requires [Inno Setup 6](https://jrsoftware.org/isinfo.php)) |
| Linux | `./build.sh` | `.AppImage`, `.deb`, `.tar.gz` |
| macOS | `./build.sh` | `.dmg`, zipped `.app` |

Run the test suite with `pytest`. Regenerate the screenshots with `python scripts/screenshots.py`.

Pushing a tag `vX.Y.Z` triggers [the release workflow](.github/workflows/build.yml), which builds all platforms and publishes a GitHub Release.

## FAQ

**Does RuleBox send data anywhere?**
No. There is no telemetry, no account and no network access; content matching runs locally.

**Are subfolders watched?**
No. Only the folders you add are watched, so files RuleBox has already sorted into subfolders are left alone.

**Where is configuration stored?**
`%APPDATA%\RuleBox` on Windows, `~/Library/Application Support/RuleBox` on macOS, `~/.config/rulebox` on Linux.

**Is RuleBox affiliated with Hazel?**
No. It is an independent project.

## Contributing

Bug reports, recipes and pull requests are welcome. See [CONTRIBUTING.md](CONTRIBUTING.md).

## License

[MIT](LICENSE)
