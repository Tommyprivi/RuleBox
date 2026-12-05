<div align="center">

<img src="assets/rulebox-256.png" width="112" alt="RuleBox logo">

# RuleBox

### The free, open-source, cross-platform alternative to Hazel.

**Your Downloads folder, organized forever.** Create simple *IF → THEN* rules once, and RuleBox quietly sorts, renames, unzips and files everything for you on **Windows, macOS and Linux**. 100% offline. No account. No AI. No subscription.

[![License: MIT](https://img.shields.io/badge/License-MIT-6366F1.svg)](LICENSE)
[![Platform](https://img.shields.io/badge/platform-Windows%20%7C%20macOS%20%7C%20Linux-0EA5E9.svg)](#-download)
[![Latest release](https://img.shields.io/github/v/release/Tommyprivi/RuleBox?color=22C55E&label=download)](https://github.com/Tommyprivi/RuleBox/releases/latest)
[![Build](https://img.shields.io/github/actions/workflow/status/Tommyprivi/RuleBox/build.yml?label=build)](https://github.com/Tommyprivi/RuleBox/actions)
[![Downloads](https://img.shields.io/github/downloads/Tommyprivi/RuleBox/total?color=F59E0B)](https://github.com/Tommyprivi/RuleBox/releases)

[**⬇️ Download**](#-download) · [Features](#-features) · [Rule Recipes](#-rule-recipes) · [Build from source](#-build-from-source) · [FAQ](#-faq)

<!-- Replace with a real screenshot or GIF: docs/screenshots/hero.gif -->
<img src="docs/screenshots/hero.png" width="860" alt="RuleBox main window">

</div>

---

## ✨ Features

### 🧩 Visual rule builder
Build rules like sentences: **IF** *extension is pdf* **AND** *name contains "invoice"* **THEN** *move to* `Documents/Invoices/{Year}`.
Conditions: extension, name (contains / starts with / ends with / regex), file kind, size, created / modified date, **file content**, **camera model**, **date taken**.

<img src="docs/screenshots/rule-editor.png" width="720" alt="Rule editor">

### 🔍 Deep content & metadata matching
RuleBox can look *inside* your files, completely offline:
- **PDF, DOCX, ODT, TXT, Markdown, CSV…** — "if the text contains *Invoice* or *Amazon*, file it under Receipts".
- **Photos (EXIF)** — match by camera model (`iPhone 15 Pro`, `Canon EOS R6`) and sort by the date the photo was **taken**, not copied.

### 🪄 Magic Drop Zone
A tiny floating window that stays on top of everything. Press **Ctrl + Alt + Space** (or use the tray menu), drop a pile of messy files on it, and watch them fly to the right place.

<img src="docs/screenshots/drop-zone.gif" width="420" alt="Magic Drop Zone">

### 📅 Dynamic auto-subfolders
Use tokens in folder names and file names. Missing folders are created for you.

| Token | Example | Token | Example |
|---|---|---|---|
| `{Year}` | `2026` | `{Ext}` | `pdf` |
| `{Month}` | `December` | `{ParentFolder}` | `Downloads` |
| `{month}` | `12` | `{camera}` | `iPhone 15 Pro` |
| `{day}` | `05` | `{kind}` | `Document` |
| `{date}` | `2026-12-05` | `{original_name}` | `IMG_0042` |

`Photos/{Year}/{Month}/` → `Photos/2026/December/IMG_0042.jpg`

### ⛓️ Chained actions
One rule, many steps, run in order:
**Extract ZIP → Move the extracted files to `Projects/{Year}` → Send the ZIP to the Trash.**
Also: Move, Copy, Rename (with tokens), Move to Trash.

### 🧪 Dry-run before you trust it
Hit **Test rule** to see exactly what *would* happen to every file — without touching anything.

### ↩️ One-click Undo
Every action is logged in the **Activity Log**. Made a mistake? Click **Undo** — even files sent to the Trash come back. RuleBox never overwrites a file: name clashes get `(1)`, `(2)`…

<img src="docs/screenshots/activity-log.png" width="720" alt="Activity Log with Undo">

### 🌗 Feels native everywhere
Dark & light themes (or follow the system), system tray / menu bar icon, runs on startup, tiny CPU use while idle.

---

## ⬇️ Download

**No Python needed.** Grab the file for your system from the [**latest release**](https://github.com/Tommyprivi/RuleBox/releases/latest):

| System | File | How to install |
|---|---|---|
| 🪟 **Windows 10/11** | `RuleBox-x.y.z-Windows-Setup.exe` | Double-click and follow the wizard (no admin rights needed) |
| 🪟 Windows (portable) | `RuleBox-x.y.z-Windows-Portable.exe` | Just run it — nothing is installed |
| 🍎 **macOS** (Apple Silicon / Intel) | `RuleBox-x.y.z-macOS-arm64.dmg` / `-x86_64.dmg` | Open the DMG, drag RuleBox to Applications |
| 🐧 **Linux** (any distro) | `RuleBox-x.y.z-x86_64.AppImage` | `chmod +x RuleBox-*.AppImage` and run it |
| 🐧 Debian / Ubuntu | `rulebox_x.y.z_amd64.deb` | `sudo apt install ./rulebox_*.deb` |

> **First launch warnings** — RuleBox is free, so the builds are not signed with a paid certificate.
> **Windows:** if SmartScreen appears, click *More info → Run anyway*.
> **macOS:** right-click RuleBox in Applications → *Open* → *Open* (only the first time). For the global shortcut, allow RuleBox in *System Settings → Privacy & Security → Accessibility*.

---

## 📦 Rule Recipes

Recipes are shareable JSON files with ready-made rules. Three packs ship built in — open the **Recipes** page and click *Add to my rules*:

| Pack | What it does |
|---|---|
| 🎓 **Student Pack** | Lecture slides, assignments & homework, research papers, course ZIPs (unzipped automatically) and screenshots each get their own place |
| 💻 **Developer Pack** | Unpacks GitHub source archives, files installers, datasets, code snippets and fonts, and bins installers you no longer need |
| 📷 **Photo Organizer** | Sorts photos by *date taken* (EXIF) into `Photos/2026/December`, splits RAW, iPhone shots, screenshots and videos |

Share your own: **Rules → Share → Export all rules** (or *Export as recipe* from a single rule's menu), and anyone can import it with **Rules → Share → Import recipe**. Imported rules start *disabled* so you can review them first.

<details>
<summary><b>Example recipe file</b> (<code>receipts.rulebox.json</code>)</summary>

```json
{
  "format": "rulebox-recipe",
  "version": 1,
  "name": "Receipts & Invoices",
  "description": "Files every invoice into a folder per year and month.",
  "author": "you",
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
    },
    {
      "name": "Unzip downloads, then tidy up",
      "match": "all",
      "conditions": [{ "field": "extension", "operator": "is", "value": "zip" }],
      "actions": [
        { "type": "extract" },
        { "type": "move_extracted", "folder": "Downloads/Unzipped/{Year}" },
        { "type": "trash" }
      ]
    }
  ]
}
```
</details>

Made a great recipe? Open a pull request adding it to [`rulebox/recipes/`](rulebox/recipes) 💜

---

## 🛠️ Build from source

Requirements: **Python 3.10+** (3.12 recommended).

```bash
git clone https://github.com/Tommyprivi/RuleBox.git
cd RuleBox
python -m venv .venv
# Windows: .venv\Scripts\activate     macOS/Linux: source .venv/bin/activate
pip install -r requirements-dev.txt
python main.py
```

**Make the installers yourself**

| System | Command | Output in `release/` |
|---|---|---|
| Windows | double-click **`build.bat`** | Setup `.exe` (needs [Inno Setup 6](https://jrsoftware.org/isinfo.php): `winget install JRSoftware.InnoSetup`) + portable `.exe` |
| Linux | `./build.sh` | `.AppImage`, `.deb`, `.tar.gz` |
| macOS | `./build.sh` | `.dmg` + zipped `.app` |

**Automatic releases:** push a tag and GitHub Actions builds all platforms and publishes a Release:

```bash
git tag v1.0.0
git push origin v1.0.0
```

Run the tests with `pytest`.

---

## ❓ FAQ

**Is it really free?** Yes — MIT licensed, forever. No ads, no telemetry, no account.

**Does it upload my files anywhere?** Never. RuleBox works 100% offline; content matching happens on your computer.

**Can it delete my files?** Only if you add a *Move to Trash* action — and even then they go to the system Trash and can be restored with Undo.

**Does it watch subfolders?** It watches the folders you add (not their subfolders), so files it has already sorted are left alone.

**Where are my settings?** Windows `%APPDATA%\RuleBox`, macOS `~/Library/Application Support/RuleBox`, Linux `~/.config/rulebox`.

**Is it affiliated with Hazel?** No. RuleBox is an independent project inspired by the idea of rule-based folder automation.

---

## 🤝 Contributing

Bug reports, recipes, translations and pull requests are very welcome — see [CONTRIBUTING.md](CONTRIBUTING.md).

If RuleBox saves you time, please **⭐ star the repo** — it really helps others find it.

<div align="center"><sub>Made with 💜 by the RuleBox contributors · <a href="LICENSE">MIT License</a></sub></div>
