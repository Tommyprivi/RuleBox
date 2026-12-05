"""RuleBox UI kit: theme, icons and widgets in a clean Raycast/Linear style. Pure PySide6 (LGPL), MIT code."""
from __future__ import annotations

import sys
from pathlib import Path

from PySide6.QtCore import (
    Property, QByteArray, QEasingCurve, QObject, QPropertyAnimation, QRectF, QSize, Qt, QTimer, Signal,
)
from PySide6.QtGui import QColor, QFont, QIcon, QPainter, QPixmap
from PySide6.QtSvg import QSvgRenderer
from PySide6.QtWidgets import (
    QAbstractButton, QApplication, QComboBox, QDialog, QFrame, QGraphicsOpacityEffect, QHBoxLayout, QLabel,
    QListView, QPushButton, QScrollArea, QSizePolicy, QToolButton, QVBoxLayout, QWidget,
)

# --------------------------------------------------------------------------- #
# Theme
# --------------------------------------------------------------------------- #
ACCENT = "#6366F1"
GREEN = "#22C55E"
RED = "#EF4444"
AMBER = "#F59E0B"

PALETTES = {
    "dark": {
        "bg": "#0E0E11", "sidebar": "#131317", "surface": "#18181D", "surface2": "#1E1E24", "hover": "#23232A",
        "border": "#27272F", "border2": "#33333C", "text": "#EDEDF0", "muted": "#8B8B95", "faint": "#5C5C66",
        "input": "#141418", "accent": ACCENT, "accent_hover": "#7477F3", "on_accent": "#FFFFFF",
        "selection": "#6366F133", "shadow": "#000000",
    },
    "light": {
        "bg": "#FAFAFB", "sidebar": "#F3F3F5", "surface": "#FFFFFF", "surface2": "#F7F7F9", "hover": "#EFEFF2",
        "border": "#E5E5EA", "border2": "#D6D6DD", "text": "#17171B", "muted": "#6B6B75", "faint": "#A1A1AA",
        "input": "#FFFFFF", "accent": ACCENT, "accent_hover": "#5154E8", "on_accent": "#FFFFFF",
        "selection": "#6366F122", "shadow": "#00000022",
    },
}


def _system_is_dark() -> bool:
    try:
        hints = QApplication.styleHints()
        return hints.colorScheme() == Qt.ColorScheme.Dark
    except Exception:
        return True


class ThemeManager(QObject):
    changed = Signal()

    def __init__(self):
        super().__init__()
        self.mode = "dark"       # dark | light | system
        self.name = "dark"       # resolved: dark | light

    @property
    def c(self) -> dict:
        return PALETTES[self.name]

    def is_dark(self) -> bool:
        return self.name == "dark"

    def apply(self, mode: str) -> None:
        self.mode = mode if mode in ("dark", "light", "system") else "dark"
        self.name = ("dark" if _system_is_dark() else "light") if self.mode == "system" else self.mode
        app = QApplication.instance()
        if app is not None:
            app.setStyleSheet(build_qss(self.c))
        _icon_cache.clear()
        self.changed.emit()


theme = ThemeManager()


def ui_font() -> QFont:
    font = QFont()
    if sys.platform == "win32":
        font.setFamilies(["Segoe UI Variable Text", "Segoe UI", "Arial"])
    elif sys.platform == "darwin":
        font.setFamilies([".AppleSystemUIFont", "SF Pro Text", "Helvetica Neue"])
    else:
        font.setFamilies(["Inter", "Cantarell", "Ubuntu", "Noto Sans", "DejaVu Sans"])
    font.setPointSizeF(10 if sys.platform != "darwin" else 13)
    font.setHintingPreference(QFont.HintingPreference.PreferNoHinting)
    return font


def build_qss(c: dict) -> str:
    return f"""
    QWidget {{ color: {c['text']}; font-size: 13px; }}
    QMainWindow, #Root, QDialog {{ background: {c['bg']}; }}
    #Sidebar {{ background: {c['sidebar']}; border-right: 1px solid {c['border']}; }}
    #Content, #PageView, QScrollArea, QScrollArea > QWidget > QWidget {{ background: transparent; border: none; }}

    QLabel[role="title"] {{ font-size: 24px; font-weight: 650; letter-spacing: -0.3px; }}
    QLabel[role="h2"] {{ font-size: 16px; font-weight: 600; }}
    QLabel[role="strong"] {{ font-weight: 600; }}
    QLabel[role="muted"] {{ color: {c['muted']}; }}
    QLabel[role="caption"] {{ color: {c['muted']}; font-size: 12px; }}
    QLabel[role="section"] {{ color: {c['faint']}; font-size: 11px; font-weight: 700; letter-spacing: 1px; }}
    QLabel[role="brand"] {{ font-size: 15px; font-weight: 700; }}

    #Card {{ background: {c['surface']}; border: 1px solid {c['border']}; border-radius: 12px; }}
    #Card:hover {{ border-color: {c['border2']}; }}
    #Card[flat="true"]:hover {{ border-color: {c['border']}; }}

    QPushButton {{
        background: {c['surface2']}; border: 1px solid {c['border']}; border-radius: 8px;
        padding: 6px 14px; min-height: 20px; font-weight: 500;
    }}
    QPushButton:hover {{ background: {c['hover']}; border-color: {c['border2']}; }}
    QPushButton:pressed {{ background: {c['border']}; }}
    QPushButton:disabled {{ color: {c['faint']}; background: transparent; }}
    QPushButton[kind="primary"] {{ background: {c['accent']}; border-color: {c['accent']}; color: {c['on_accent']}; }}
    QPushButton[kind="primary"]:hover {{ background: {c['accent_hover']}; border-color: {c['accent_hover']}; }}
    QPushButton[kind="danger"] {{ color: {RED}; }}
    QPushButton[kind="ghost"] {{ background: transparent; border-color: transparent; }}
    QPushButton[kind="ghost"]:hover {{ background: {c['hover']}; }}
    QPushButton[kind="nav"] {{
        background: transparent; border: none; border-radius: 7px; padding: 7px 10px; text-align: left;
        color: {c['muted']}; font-weight: 500;
    }}
    QPushButton[kind="nav"]:hover {{ background: {c['hover']}; color: {c['text']}; }}
    QPushButton[kind="nav"]:checked {{ background: {c['hover']}; color: {c['text']}; font-weight: 600; }}

    QToolButton {{ background: transparent; border: none; border-radius: 7px; padding: 5px; }}
    QToolButton:hover {{ background: {c['hover']}; }}
    QToolButton:pressed {{ background: {c['border']}; }}

    QLineEdit, QComboBox {{
        background: {c['input']}; border: 1px solid {c['border']}; border-radius: 8px;
        padding: 6px 10px; min-height: 20px; selection-background-color: {c['accent']};
    }}
    QLineEdit:hover, QComboBox:hover {{ border-color: {c['border2']}; }}
    QLineEdit:focus, QComboBox:focus {{ border-color: {c['accent']}; }}
    QLineEdit[invalid="true"] {{ border-color: {RED}; }}
    QComboBox::drop-down {{ border: none; width: 22px; }}
    QComboBox::down-arrow {{ image: none; width: 0; }}
    QComboBox QAbstractItemView {{
        background: {c['surface']}; border: 1px solid {c['border2']}; border-radius: 8px; padding: 4px;
        outline: none; selection-background-color: {c['hover']}; selection-color: {c['text']};
    }}
    QComboBox QAbstractItemView::item {{ min-height: 28px; padding: 0 8px; border-radius: 6px; }}

    QMenu {{ background: {c['surface']}; border: 1px solid {c['border2']}; border-radius: 10px; padding: 5px; }}
    QMenu::item {{ padding: 7px 22px 7px 12px; border-radius: 6px; }}
    QMenu::item:selected {{ background: {c['hover']}; }}
    QMenu::item:disabled {{ color: {c['faint']}; }}
    QMenu::separator {{ height: 1px; background: {c['border']}; margin: 5px 8px; }}
    QMenu::icon {{ padding-left: 8px; }}

    QToolTip {{ background: {c['surface2']}; color: {c['text']}; border: 1px solid {c['border2']};
                border-radius: 6px; padding: 5px 8px; }}

    QScrollBar:vertical {{ background: transparent; width: 10px; margin: 2px; }}
    QScrollBar::handle:vertical {{ background: {c['border2']}; border-radius: 3px; min-height: 30px; margin: 0 2px; }}
    QScrollBar::handle:vertical:hover {{ background: {c['faint']}; }}
    QScrollBar:horizontal {{ background: transparent; height: 10px; margin: 2px; }}
    QScrollBar::handle:horizontal {{ background: {c['border2']}; border-radius: 3px; min-width: 30px; margin: 2px 0; }}
    QScrollBar::add-line, QScrollBar::sub-line, QScrollBar::add-page, QScrollBar::sub-page {{
        background: none; border: none; width: 0; height: 0; }}

    QTableWidget {{ background: {c['surface']}; border: 1px solid {c['border']}; border-radius: 10px;
                    gridline-color: transparent; alternate-background-color: {c['surface2']}; }}
    QTableWidget::item {{ padding: 6px 8px; border: none; }}
    QHeaderView::section {{ background: {c['surface']}; color: {c['muted']}; border: none;
                            border-bottom: 1px solid {c['border']}; padding: 8px; font-weight: 600; }}
    QTableCornerButton::section {{ background: {c['surface']}; border: none; }}

    #Toast {{ background: {c['surface2']}; border: 1px solid {c['border2']}; border-radius: 10px; }}
    #DialogFooter {{ background: {c['surface2']}; border-top: 1px solid {c['border']}; }}
    """


# --------------------------------------------------------------------------- #
# Icons (inline SVG, drawn for RuleBox — stroke icons recolored per theme)
# --------------------------------------------------------------------------- #
_P = {
    "folder": '<path d="M3 7.5A2.5 2.5 0 0 1 5.5 5H9l2 2.2h7.5A2.5 2.5 0 0 1 21 9.7v7.8a2.5 2.5 0 0 1-2.5 2.5h-13A2.5 2.5 0 0 1 3 17.5z"/>',
    "folder_plus": '<path d="M3 7.5A2.5 2.5 0 0 1 5.5 5H9l2 2.2h7.5A2.5 2.5 0 0 1 21 9.7v7.8a2.5 2.5 0 0 1-2.5 2.5h-13A2.5 2.5 0 0 1 3 17.5z"/><path d="M12 11v5M9.5 13.5h5"/>',
    "plus": '<path d="M12 5v14M5 12h14"/>',
    "rules": '<path d="M4 6h9M17 6h3M4 12h3M11 12h9M4 18h11M19 18h1"/><circle cx="15" cy="6" r="2"/><circle cx="9" cy="12" r="2"/><circle cx="17" cy="18" r="2"/>',
    "recipes": '<path d="M12 3l8.5 4.5L12 12 3.5 7.5z"/><path d="M3.5 7.5v9L12 21l8.5-4.5v-9M12 12v9"/>',
    "history": '<circle cx="12" cy="12" r="8.5"/><path d="M12 7.5V12l3 2"/>',
    "settings": '<circle cx="12" cy="12" r="3"/><path d="M12 2.8v2.4M12 18.8v2.4M2.8 12h2.4M18.8 12h2.4M5.5 5.5l1.7 1.7M16.8 16.8l1.7 1.7M5.5 18.5l1.7-1.7M16.8 7.2l1.7-1.7"/><circle cx="12" cy="12" r="6.5"/>',
    "sun": '<circle cx="12" cy="12" r="4"/><path d="M12 2.5v2M12 19.5v2M2.5 12h2M19.5 12h2M5.3 5.3l1.4 1.4M17.3 17.3l1.4 1.4M5.3 18.7l1.4-1.4M17.3 6.7l1.4-1.4"/>',
    "moon": '<path d="M20.5 13.2A8.5 8.5 0 1 1 10.8 3.5a6.6 6.6 0 0 0 9.7 9.7z"/>',
    "pause": '<path d="M9 5.5v13M15 5.5v13"/>',
    "play": '<path d="M7.5 5.2l11 6.8-11 6.8z"/>',
    "refresh": '<path d="M19.5 11A7.5 7.5 0 0 0 5.6 7.5M4.5 4.5v3.2h3.2M4.5 13a7.5 7.5 0 0 0 13.9 3.5M19.5 19.5v-3.2h-3.2"/>',
    "more": '<circle cx="6" cy="12" r="1.3" fill="currentColor"/><circle cx="12" cy="12" r="1.3" fill="currentColor"/><circle cx="18" cy="12" r="1.3" fill="currentColor"/>',
    "trash": '<path d="M4.5 7h15M10 11v6M14 11v6M6.5 7l.8 11.2A2 2 0 0 0 9.3 20h5.4a2 2 0 0 0 2-1.8L17.5 7M9.5 7V4.5h5V7"/>',
    "edit": '<path d="M4.5 19.5h3.8L19 8.8a2.2 2.2 0 0 0-3.1-3.1L5.2 16.4z"/><path d="M14.5 7l2.5 2.5"/>',
    "eye": '<path d="M2.5 12S6 5.5 12 5.5 21.5 12 21.5 12 18 18.5 12 18.5 2.5 12 2.5 12z"/><circle cx="12" cy="12" r="2.8"/>',
    "x": '<path d="M6.5 6.5l11 11M17.5 6.5l-11 11"/>',
    "undo": '<path d="M9 14.5L4.5 10 9 5.5"/><path d="M4.5 10h10a5 5 0 0 1 0 10h-3"/>',
    "search": '<circle cx="11" cy="11" r="6.5"/><path d="M20 20l-4.2-4.2"/>',
    "drop": '<path d="M4 13.5h4.2l1.8 2.7h4l1.8-2.7H20"/><path d="M6.2 5.5h11.6L20 13.5v5a1.5 1.5 0 0 1-1.5 1.5h-13A1.5 1.5 0 0 1 4 18.5v-5z"/>',
    "import": '<path d="M12 4v11M7.5 10.5L12 15l4.5-4.5M5 20h14"/>',
    "export": '<path d="M12 15V4M7.5 8.5L12 4l4.5 4.5M5 20h14"/>',
    "move": '<path d="M5 12h14M13 6l6 6-6 6"/>',
    "copy": '<rect x="9" y="9" width="11" height="11" rx="2"/><path d="M5 15V6a1.5 1.5 0 0 1 1.5-1.5H15"/>',
    "rename": '<path d="M4 7V5h10v2M9 5v14M7 19h4"/><path d="M15 13h5M15 17h5"/>',
    "zip": '<path d="M6.5 3h8L19 7.5V20a1 1 0 0 1-1 1H6.5a1 1 0 0 1-1-1V4a1 1 0 0 1 1-1z"/><path d="M11 5.5h2M11 8.5h2M11 11.5h2M11 14.5h2v3h-2z"/>',
    "check": '<path d="M5 12.5l4.5 4.5L19 7.5"/>',
    "chevron": '<path d="M6.5 9.5l5.5 5.5 5.5-5.5"/>',
    "up": '<path d="M12 19V5M6.5 10.5L12 5l5.5 5.5"/>',
    "down": '<path d="M12 5v14M6.5 13.5L12 19l5.5-5.5"/>',
    "power": '<path d="M12 3.5v8"/><path d="M6.6 6.6a7.5 7.5 0 1 0 10.8 0"/>',
    "info": '<circle cx="12" cy="12" r="8.5"/><path d="M12 11v5.5M12 7.8v.2"/>',
    "camera": '<path d="M4 8.5h3L8.8 6h6.4L17 8.5h3V19H4z"/><circle cx="12" cy="13.5" r="3.2"/>',
    "code": '<path d="M8.5 7L3.5 12l5 5M15.5 7l5 5-5 5"/>',
    "school": '<path d="M2.5 9L12 4.5 21.5 9 12 13.5z"/><path d="M6.5 11v4.8c3.2 2.3 7.8 2.3 11 0V11M21.5 9v5"/>',
    "box": '<path d="M12 3l8.5 4.5L12 12 3.5 7.5z"/><path d="M3.5 7.5v9L12 21l8.5-4.5v-9M12 12v9"/>',
    "bell": '<path d="M6 16.5V11a6 6 0 0 1 12 0v5.5l1.5 2h-15z"/><path d="M10 20.5a2 2 0 0 0 4 0"/>',
    "keyboard": '<rect x="3" y="6" width="18" height="12" rx="2"/><path d="M7 10h.01M11 10h.01M15 10h.01M7 14h10"/>',
    "palette": '<path d="M12 3.5a8.5 8.5 0 0 0 0 17c1.2 0 1.8-.8 1.8-1.7 0-1.3-1-1.6-1-2.8 0-1 .8-1.6 1.8-1.6h2a3.9 3.9 0 0 0 3.9-3.9C20.5 6.6 16.7 3.5 12 3.5z"/><circle cx="7.8" cy="11" r="1" fill="currentColor"/><circle cx="10.5" cy="7.5" r="1" fill="currentColor"/><circle cx="14.8" cy="7.8" r="1" fill="currentColor"/>',
    "home": '<path d="M4 10.5L12 4l8 6.5V20h-5v-6h-6v6H4z"/>',
}

_icon_cache: dict = {}


def icon_pixmap(name: str, color: str | None = None, size: int = 18) -> QPixmap:
    color = color or theme.c["text"]
    app = QApplication.instance()
    dpr = app.devicePixelRatio() if app else 1.0
    key = (name, color, size, dpr)
    if key in _icon_cache:
        return _icon_cache[key]
    body = _P.get(name, _P["box"]).replace("currentColor", color)
    svg = (f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 24 24" fill="none" stroke="{color}" '
           f'stroke-width="1.7" stroke-linecap="round" stroke-linejoin="round">{body}</svg>')
    renderer = QSvgRenderer(QByteArray(svg.encode()))
    px = QPixmap(int(size * dpr), int(size * dpr))
    px.fill(Qt.GlobalColor.transparent)
    painter = QPainter(px)
    renderer.render(painter)
    painter.end()
    px.setDevicePixelRatio(dpr)
    _icon_cache[key] = px
    return px


def icon(name: str, color: str | None = None, size: int = 18) -> QIcon:
    return QIcon(icon_pixmap(name, color, size))


def resource_path(relative: str) -> Path:
    base = Path(getattr(sys, "_MEIPASS", Path(__file__).resolve().parents[2]))
    return base / relative


def app_icon() -> QIcon:
    ico = QIcon()
    for name in ("rulebox.ico", "rulebox.png"):
        path = resource_path(f"assets/{name}")
        if path.exists():
            ico.addFile(str(path))
    return ico


# --------------------------------------------------------------------------- #
# Widgets
# --------------------------------------------------------------------------- #
def label(text: str = "", role: str = "", wrap: bool = False) -> QLabel:
    lbl = QLabel(text)
    if role:
        lbl.setProperty("role", role)
    lbl.setWordWrap(wrap)
    return lbl


class ElidedLabel(QLabel):
    """Shortens text with '…' to fit, instead of growing or wrapping. Full text is in the tooltip."""

    def __init__(self, text: str = "", role: str = "", mode=Qt.TextElideMode.ElideMiddle, tooltip: str | None = None):
        super().__init__()
        self._full, self._mode = text, mode
        if role:
            self.setProperty("role", role)
        self.setToolTip(tooltip if tooltip is not None else text)
        self.setMinimumWidth(30)
        self.setSizePolicy(QSizePolicy.Policy.Ignored, QSizePolicy.Policy.Preferred)
        super().setText(text)

    def setFullText(self, text: str) -> None:
        self._full = text
        self._elide()

    def resizeEvent(self, e):
        super().resizeEvent(e)
        self._elide()

    def _elide(self) -> None:
        shown = self.fontMetrics().elidedText(self._full, self._mode, max(self.width() - 2, 10))
        if shown != self.text():
            super().setText(shown)


class Button(QPushButton):
    def __init__(self, text: str = "", icon_name: str | None = None, kind: str = "secondary", tooltip: str = ""):
        super().__init__(text)
        self.icon_name = icon_name
        self.setProperty("kind", kind)
        self.setCursor(Qt.CursorShape.PointingHandCursor)
        if tooltip:
            self.setToolTip(tooltip)
        self.setIconSize(QSize(16, 16))
        theme.changed.connect(self._recolor)
        self._recolor()

    def setKind(self, kind: str) -> None:
        self.setProperty("kind", kind)
        self.style().unpolish(self)
        self.style().polish(self)
        self._recolor()

    def setIconName(self, name: str | None) -> None:
        self.icon_name = name
        self._recolor()

    def _recolor(self) -> None:
        if not self.icon_name:
            self.setIcon(QIcon())
            return
        kind = self.property("kind")
        color = theme.c["on_accent"] if kind == "primary" else RED if kind == "danger" else \
            theme.c["muted"] if kind == "nav" and not self.isChecked() else theme.c["text"]
        self.setIcon(icon(self.icon_name, color, 16))

    def nextCheckState(self):
        super().nextCheckState()
        self._recolor()

    def checkStateSet(self):
        super().checkStateSet()
        self._recolor()


class IconButton(QToolButton):
    def __init__(self, icon_name: str, tooltip: str = "", size: int = 18, color: str | None = None):
        super().__init__()
        self.icon_name, self._size, self._color = icon_name, size, color
        self.setToolTip(tooltip)
        self.setCursor(Qt.CursorShape.PointingHandCursor)
        self.setIconSize(QSize(size, size))
        self.setFixedSize(size + 14, size + 14)
        theme.changed.connect(self._recolor)
        self._recolor()

    def setIconName(self, name: str, tooltip: str | None = None) -> None:
        self.icon_name = name
        if tooltip is not None:
            self.setToolTip(tooltip)
        self._recolor()

    def _recolor(self) -> None:
        self.setIcon(icon(self.icon_name, self._color or theme.c["muted"], self._size))


class IconLabel(QLabel):
    def __init__(self, icon_name: str, size: int = 18, color: str | None = None):
        super().__init__()
        self.icon_name, self._size, self._color = icon_name, size, color
        self.setFixedSize(size, size)
        theme.changed.connect(self._recolor)
        self._recolor()

    def _recolor(self) -> None:
        self.setPixmap(icon_pixmap(self.icon_name, self._color or theme.c["muted"], self._size))


class Switch(QAbstractButton):
    """iOS / Windows 11 style toggle."""

    toggledByUser = Signal(bool)

    def __init__(self, checked: bool = False, tooltip: str = ""):
        super().__init__()
        self.setCheckable(True)
        self.setChecked(checked)
        self.setCursor(Qt.CursorShape.PointingHandCursor)
        self.setFixedSize(38, 22)
        self.setToolTip(tooltip)
        self._pos = 1.0 if checked else 0.0
        self._anim = QPropertyAnimation(self, b"knob", self)
        self._anim.setDuration(140)
        self._anim.setEasingCurve(QEasingCurve.Type.OutCubic)
        self.toggled.connect(self._animate)
        self.clicked.connect(lambda: self.toggledByUser.emit(self.isChecked()))
        theme.changed.connect(self.update)

    def _get_knob(self) -> float:
        return self._pos

    def _set_knob(self, value: float) -> None:
        self._pos = value
        self.update()

    knob = Property(float, _get_knob, _set_knob)

    def _animate(self, on: bool) -> None:
        self._anim.stop()
        self._anim.setStartValue(self._pos)
        self._anim.setEndValue(1.0 if on else 0.0)
        self._anim.start()

    def setCheckedSilently(self, on: bool) -> None:
        self.blockSignals(True)
        self.setChecked(on)
        self.blockSignals(False)
        self._pos = 1.0 if on else 0.0
        self.update()

    def paintEvent(self, _e):
        c = theme.c
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        track = QColor(c["accent"]) if self.isChecked() else QColor(c["border2"])
        if not self.isEnabled():
            track.setAlpha(90)
        p.setPen(Qt.PenStyle.NoPen)
        p.setBrush(track)
        p.drawRoundedRect(QRectF(0, 0, self.width(), self.height()), 11, 11)
        x = 3 + self._pos * (self.width() - self.height())
        p.setBrush(QColor("#FFFFFF"))
        p.drawEllipse(QRectF(x, 3, self.height() - 6, self.height() - 6))

    def sizeHint(self):
        return QSize(38, 22)


class Pill(QLabel):
    def __init__(self, text: str, color: str = ACCENT, width: int | None = None):
        super().__init__(text)
        self.setAlignment(Qt.AlignmentFlag.AlignCenter)
        if width:
            self.setFixedWidth(width)
        self.set_color(color)

    def set_color(self, color: str) -> None:
        q = QColor(color)
        r, g, b = q.red(), q.green(), q.blue()
        self.setStyleSheet(
            f"QLabel {{ color: {color}; background: rgba({r},{g},{b},36); border: 1px solid rgba({r},{g},{b},80);"
            f" border-radius: 9px; padding: 1px 8px; font-size: 11px; font-weight: 650; }}")


class Card(QFrame):
    def __init__(self, flat: bool = False):
        super().__init__()
        self.setObjectName("Card")
        if flat:
            self.setProperty("flat", True)


class ComboBox(QComboBox):
    """QComboBox with a styled popup, a chevron and item data helpers."""

    def __init__(self, items: dict[str, str] | None = None, current: str | None = None, width: int | None = None):
        super().__init__()
        self.setView(QListView())
        self.view().window().setWindowFlags(
            Qt.WindowType.Popup | Qt.WindowType.FramelessWindowHint | Qt.WindowType.NoDropShadowWindowHint)
        self.view().window().setAttribute(Qt.WidgetAttribute.WA_TranslucentBackground)
        self.setCursor(Qt.CursorShape.PointingHandCursor)
        if width:
            self.setFixedWidth(width)
        if items:
            self.set_items(items, current)

    def set_items(self, items: dict[str, str], current: str | None = None) -> None:
        self.blockSignals(True)
        self.clear()
        for key, text in items.items():
            self.addItem(text, key)
        if current is not None:
            self.select(current)
        self.blockSignals(False)

    def select(self, key) -> None:
        for i in range(self.count()):
            if self.itemData(i) == key:
                self.setCurrentIndex(i)
                return

    def paintEvent(self, e):
        super().paintEvent(e)
        p = QPainter(self)
        px = icon_pixmap("chevron", theme.c["muted"], 14)
        p.drawPixmap(self.width() - 24, (self.height() - 14) // 2, px)


class Page(QScrollArea):
    """Scrollable page with a title, subtitle, a right-aligned toolbar and a body."""

    def __init__(self, title: str, subtitle: str):
        super().__init__()
        self.setWidgetResizable(True)
        self.setFrameShape(QFrame.Shape.NoFrame)
        self.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        view = QWidget()
        view.setObjectName("PageView")
        self.setWidget(view)
        outer = QVBoxLayout(view)
        outer.setContentsMargins(40, 34, 40, 34)
        outer.setSpacing(0)

        header = QHBoxLayout()
        titles = QVBoxLayout()
        titles.setSpacing(3)
        titles.addWidget(label(title, "title"))
        self.subtitle = label(subtitle, "muted")
        titles.addWidget(self.subtitle)
        header.addLayout(titles, 1)
        self.toolbar = QHBoxLayout()
        self.toolbar.setSpacing(8)
        header.addLayout(self.toolbar)
        outer.addLayout(header)
        outer.addSpacing(24)

        self.body = QVBoxLayout()
        self.body.setSpacing(8)
        outer.addLayout(self.body)
        outer.addStretch(1)

    def clear_body(self) -> None:
        clear_layout(self.body)

    @staticmethod
    def empty_state(icon_name: str, title: str, text: str, action: QWidget | None = None) -> QWidget:
        box = QWidget()
        lay = QVBoxLayout(box)
        lay.setContentsMargins(0, 70, 0, 70)
        lay.setSpacing(6)
        lay.setAlignment(Qt.AlignmentFlag.AlignCenter)
        ic = IconLabel(icon_name, 34, theme.c["faint"])
        lay.addWidget(ic, 0, Qt.AlignmentFlag.AlignCenter)
        lay.addSpacing(6)
        t = label(title, "h2")
        t.setAlignment(Qt.AlignmentFlag.AlignCenter)
        lay.addWidget(t)
        c = label(text, "muted", wrap=True)
        c.setAlignment(Qt.AlignmentFlag.AlignCenter)
        c.setMaximumWidth(460)
        lay.addWidget(c, 0, Qt.AlignmentFlag.AlignCenter)
        if action:
            lay.addSpacing(10)
            lay.addWidget(action, 0, Qt.AlignmentFlag.AlignCenter)
        return box


def clear_layout(layout) -> None:
    while layout.count():
        item = layout.takeAt(0)
        if item.widget():
            item.widget().deleteLater()
        elif item.layout():
            clear_layout(item.layout())


class Dialog(QDialog):
    """Styled modal dialog: title, scrollable-friendly body and a footer with buttons."""

    def __init__(self, parent, title: str, width: int = 520):
        super().__init__(parent)
        self.setWindowTitle(title)
        self.setModal(True)
        self.setMinimumWidth(width)
        root = QVBoxLayout(self)
        root.setContentsMargins(0, 0, 0, 0)
        root.setSpacing(0)
        content = QWidget()
        self.body = QVBoxLayout(content)
        self.body.setContentsMargins(26, 24, 26, 20)
        self.body.setSpacing(12)
        self.body.addWidget(label(title, "h2"))
        root.addWidget(content, 1)

        footer = QFrame()
        footer.setObjectName("DialogFooter")
        self.footer = QHBoxLayout(footer)
        self.footer.setContentsMargins(26, 14, 26, 14)
        self.footer.setSpacing(8)
        self.footer.addStretch(1)
        root.addWidget(footer)

    def add_button(self, text: str, kind: str = "secondary", icon_name: str | None = None, role: str = "") -> Button:
        btn = Button(text, icon_name, kind)
        if role == "accept":
            btn.clicked.connect(self.accept)
            btn.setDefault(True)
        elif role == "reject":
            btn.clicked.connect(self.reject)
        self.footer.addWidget(btn)
        return btn


def confirm(parent, title: str, text: str, ok: str = "OK", danger: bool = False) -> bool:
    dlg = Dialog(parent, title, 440)
    msg = label(text, "muted", wrap=True)
    dlg.body.addWidget(msg)
    dlg.add_button("Cancel", role="reject")
    dlg.add_button(ok, "danger" if danger else "primary", role="accept")
    return dlg.exec() == QDialog.DialogCode.Accepted


class Toast(QFrame):
    """Small notification that slides in at the bottom-right of the window and fades out."""

    COLORS = {"success": GREEN, "error": RED, "info": ACCENT, "warning": AMBER}
    ICONS = {"success": "check", "error": "x", "info": "info", "warning": "info"}

    def __init__(self, parent: QWidget, kind: str, title: str, text: str = "", duration: int = 3200):
        super().__init__(parent)
        self.setObjectName("Toast")
        self.setAttribute(Qt.WidgetAttribute.WA_DeleteOnClose)
        lay = QHBoxLayout(self)
        lay.setContentsMargins(14, 11, 10, 11)
        lay.setSpacing(10)
        lay.addWidget(IconLabel(self.ICONS.get(kind, "info"), 18, self.COLORS.get(kind, ACCENT)), 0,
                      Qt.AlignmentFlag.AlignTop)
        texts = QVBoxLayout()
        texts.setSpacing(1)
        texts.addWidget(label(title, "strong"))
        if text:
            body = ElidedLabel(text, "caption", Qt.TextElideMode.ElideMiddle)
            texts.addWidget(body)
        lay.addLayout(texts, 1)
        close = IconButton("x", "Dismiss", 14)
        close.clicked.connect(self.close)
        lay.addWidget(close, 0, Qt.AlignmentFlag.AlignTop)
        self.setFixedWidth(360)
        self.adjustSize()

        self._fx = QGraphicsOpacityEffect(self)
        self.setGraphicsEffect(self._fx)
        self._fade = QPropertyAnimation(self._fx, b"opacity", self)
        self._fade.setDuration(220)
        QTimer.singleShot(duration, self._fade_out)

    def _fade_out(self) -> None:
        self._fade.setStartValue(1.0)
        self._fade.setEndValue(0.0)
        self._fade.finished.connect(self.close)
        self._fade.start()

    @staticmethod
    def show_in(window: QWidget, kind: str, title: str, text: str = "", duration: int = 3200) -> None:
        existing = [w for w in window.findChildren(Toast) if w.isVisible()]
        toast = Toast(window, kind, title, text, duration)
        y = window.height() - 20 - toast.height()
        for other in existing:
            y -= other.height() + 8
        toast.move(window.width() - toast.width() - 20, max(y, 20))
        toast.show()
        toast.raise_()
