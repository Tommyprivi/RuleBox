# PyInstaller recipe for RuleBox — works on Windows, macOS and Linux.
#   pyinstaller rulebox.spec                         -> dist/RuleBox/            (app folder; macOS: dist/RuleBox.app)
#   RULEBOX_ONEFILE=1 pyinstaller rulebox.spec       -> dist/RuleBox-Portable(.exe) single file (Windows/Linux)
import os
import sys


ONEFILE = os.environ.get("RULEBOX_ONEFILE") == "1" and sys.platform != "darwin"
IS_WIN, IS_MAC = sys.platform == "win32", sys.platform == "darwin"
import re
VERSION = re.search(r'APP_VERSION = "(.+?)"', open("rulebox/__init__.py", encoding="utf-8").read()).group(1)

# Qt modules RuleBox never uses — leaving them out keeps the download small.
EXCLUDES = [
    "tkinter", "unittest", "pydoc", "test",
    "PySide6.QtQml", "PySide6.QtQuick", "PySide6.QtQuickWidgets", "PySide6.QtOpenGL", "PySide6.QtOpenGLWidgets",
    "PySide6.QtSql", "PySide6.QtTest", "PySide6.QtDesigner", "PySide6.QtHelp", "PySide6.QtPrintSupport",
    "PySide6.QtConcurrent", "PySide6.QtDBus", "PySide6.QtUiTools", "PySide6.QtXml",
    "PIL.ImageQt", "PIL.ImageTk",
]

# pynput picks its backend at runtime; list them explicitly because importing them on a headless
# CI machine can fail and collect_submodules would then silently skip them.
PYNPUT = {
    "win32": ["pynput.keyboard._win32", "pynput.mouse._win32", "pynput._util.win32"],
    "darwin": ["pynput.keyboard._darwin", "pynput.mouse._darwin", "pynput._util.darwin"],
}.get(sys.platform, ["pynput.keyboard._xorg", "pynput.mouse._xorg", "pynput._util.xorg",
                     "pynput.keyboard._uinput", "pynput._util.uinput"])
SEND2TRASH = {"win32": ["send2trash.win"], "darwin": ["send2trash.mac"]}.get(sys.platform, ["send2trash.plat_other"])
hidden = ["send2trash", "pynput.keyboard", "pynput.mouse", "pynput._util"] + PYNPUT + SEND2TRASH

a = Analysis(
    ["main.py"],
    datas=[
        ("assets/rulebox.ico", "assets"),
        ("assets/rulebox.png", "assets"),
        ("rulebox/recipes/*.json", "rulebox/recipes"),
    ],
    hiddenimports=hidden,
    excludes=EXCLUDES,
    optimize=1,
)

# Drop Qt translations and heavy plugins RuleBox doesn't need.
DROP = ("translations", "qtwebengine", "Qt6Pdf", "Qt6Quick", "Qt6Qml", "opengl32sw", "Qt6VirtualKeyboard",
        "libQt6Pdf", "libQt6Quick", "libQt6Qml", "QtQuick", "qml")
a.datas = [d for d in a.datas if not any(x in d[0].replace("\\", "/") for x in DROP)]
a.binaries = [b for b in a.binaries if not any(x in b[0].replace("\\", "/") for x in DROP)]

pyz = PYZ(a.pure)
icon = "assets/rulebox.ico" if IS_WIN else "assets/rulebox.icns" if IS_MAC else None
common = dict(console=False, icon=icon, upx=False, version="version_info.txt" if IS_WIN else None)

if ONEFILE:
    exe = EXE(pyz, a.scripts, a.binaries, a.datas, [], name="RuleBox-Portable", **common)
else:
    exe = EXE(pyz, a.scripts, [], exclude_binaries=True, name="RuleBox", **common)
    coll = COLLECT(exe, a.binaries, a.datas, name="RuleBox", upx=False)
    if IS_MAC:
        app = BUNDLE(
            coll,
            name="RuleBox.app",
            icon="assets/rulebox.icns",
            bundle_identifier="io.github.rulebox",
            version=VERSION,
            info_plist={
                "CFBundleDisplayName": "RuleBox",
                "CFBundleShortVersionString": VERSION,
                "LSApplicationCategoryType": "public.app-category.productivity",
                "NSHighResolutionCapable": True,
                "LSUIElement": False,
                "NSAppleEventsUsageDescription": "RuleBox uses Finder to move files to the Trash.",
            },
        )
