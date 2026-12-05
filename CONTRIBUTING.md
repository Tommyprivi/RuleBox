# Contributing to RuleBox

Thanks for helping! Every contribution counts — a bug report, a new recipe, a typo fix or a big feature.

## Ground rules
- **Be kind.** Assume good intent and keep discussions friendly.
- **Offline & private by design.** RuleBox must never send data over the network. No telemetry, no AI services.
- **Never lose a file.** Any change to file operations must keep these guarantees: no overwriting, every action recorded in the history, every action undoable.
- **MIT-compatible dependencies only** (MIT, BSD, Apache-2.0, LGPL used as a library). No GPL dependencies.

## Getting started
```bash
git clone https://github.com/Tommyprivi/RuleBox.git
cd RuleBox
python -m venv .venv
source .venv/bin/activate          # Windows: .venv\Scripts\activate
pip install -r requirements-dev.txt
python main.py                     # run the app
pytest                             # run the tests
```
Tip: set `RULEBOX_DATA_DIR=/some/temp/folder` to run with a throw-away config.

## Project layout
| Path | What lives there |
|---|---|
| `rulebox/core/` | No UI code. Rules, engine, file operations, history/undo, watcher, recipes, platform helpers |
| `rulebox/ui/` | PySide6 interface. `kit.py` holds the theme, icons and shared widgets |
| `rulebox/recipes/` | Built-in recipe packs (JSON) |
| `tests/` | pytest suite |
| `installer/`, `packaging/`, `rulebox.spec` | Packaging for Windows, Linux and macOS |
| `.github/workflows/build.yml` | CI: builds every platform, publishes Releases on `v*` tags |

## Making a change
1. Open an issue first for anything bigger than a small fix, so we can agree on the approach.
2. Create a branch: `git checkout -b fix/short-description`.
3. **Write a test** in `tests/` that fails without your change (required for anything in `rulebox/core/`).
4. Keep functions small and code readable; follow the existing style (type hints, `from __future__ import annotations`).
5. Run `pytest` — everything must pass.
6. Open a pull request describing *what* and *why*. Screenshots are welcome for UI changes.

## Adding a recipe
1. Create your rules in the app, then **Rules → Share → Export all rules**.
2. Copy the file into `rulebox/recipes/your-pack.json` and give it a clear name, description and `icon`.
3. Use relative folders (like `Documents/Invoices/{Year}`) so it works on every computer.
4. `pytest` checks that every built-in recipe is valid.

## Reporting bugs
Please include your OS and RuleBox version (Settings → About), the steps to reproduce, and the relevant lines from `rulebox.log` (Settings → About → Open).

## Releasing (maintainers)
Update `APP_VERSION` in `rulebox/__init__.py`, then `git tag vX.Y.Z && git push origin vX.Y.Z`. GitHub Actions builds every platform and publishes the Release.
