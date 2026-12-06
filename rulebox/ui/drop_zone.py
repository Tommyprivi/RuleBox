"""Magic Drop Zone: a floating, always-on-top mini window — drop messy files on it to sort them instantly."""
from __future__ import annotations

from pathlib import Path

from PySide6.QtCore import QPoint, QRectF, Qt, QTimer
from PySide6.QtGui import QColor, QFont, QPainter, QPainterPath, QPen
from PySide6.QtWidgets import QApplication, QWidget

from .context import AppContext
from .kit import ACCENT, GREEN, icon_pixmap, theme


class DropZone(QWidget):
    W, H = 240, 150

    def __init__(self, ctx: AppContext):
        super().__init__(None, Qt.WindowType.Tool | Qt.WindowType.FramelessWindowHint
                         | Qt.WindowType.WindowStaysOnTopHint)
        self.ctx = ctx
        self.setAttribute(Qt.WidgetAttribute.WA_TranslucentBackground)
        self.setAcceptDrops(True)
        self.setFixedSize(self.W, self.H)
        self.setWindowTitle("RuleBox Drop Zone")
        self._hover = False
        self._message = ""
        self._drag_from: QPoint | None = None
        self._clear_timer = QTimer(self, singleShot=True, interval=2600, timeout=self._clear_message)
        theme.changed.connect(self.update)

    # -- show / hide --------------------------------------------------------- #
    def toggle(self) -> None:
        if self.isVisible():
            self.hide()
            return
        pos = self.ctx.store.setting("drop_zone_pos")
        screen = QApplication.primaryScreen().availableGeometry()
        valid = isinstance(pos, list) and len(pos) == 2 and all(isinstance(v, (int, float)) for v in pos)
        saved = QPoint(int(pos[0]), int(pos[1])) if valid else None
        if saved is not None and QApplication.screenAt(saved) is not None:
            self.move(saved)
        else:
            self.move(screen.right() - self.W - 32, screen.bottom() - self.H - 32)
        self.show()
        self.raise_()
        self.activateWindow()

    # -- drag & drop --------------------------------------------------------- #
    def dragEnterEvent(self, e):
        if e.mimeData().hasUrls():
            e.acceptProposedAction()
            self._hover = True
            self.update()

    def dragLeaveEvent(self, _e):
        self._hover = False
        self.update()

    def dropEvent(self, e):
        self._hover = False
        paths = [Path(u.toLocalFile()) for u in e.mimeData().urls() if u.isLocalFile()]
        count = self.ctx.watcher.drop(paths)
        rules = [r for r in self.ctx.store.snapshot()["rules"] if r.get("enabled", True)]
        if not rules:
            self._message = "No active rules yet"
        else:
            self._message = f"Sorting {count} file{'s' if count != 1 else ''}…" if count else "Drop files, not folders"
        e.acceptProposedAction()
        self._clear_timer.start()
        self.update()

    def _clear_message(self) -> None:
        self._message = ""
        self.update()

    # -- move the widget by dragging it ---------------------------------------- #
    def mousePressEvent(self, e):
        if e.button() == Qt.MouseButton.LeftButton:
            if QRectF(self.W - 50, 18, 26, 26).contains(e.position()):
                self.hide()
                return
            self._drag_from = e.globalPosition().toPoint() - self.frameGeometry().topLeft()

    def mouseMoveEvent(self, e):
        if self._drag_from is not None:
            self.move(e.globalPosition().toPoint() - self._drag_from)

    def mouseReleaseEvent(self, _e):
        if self._drag_from is not None:
            self._drag_from = None
            self.ctx.set_setting("drop_zone_pos", [self.x(), self.y()])

    # -- painting ------------------------------------------------------------ #
    def paintEvent(self, _e):
        c = theme.c
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        rect = QRectF(4, 4, self.W - 8, self.H - 8)
        bg = QColor(c["surface"])
        bg.setAlpha(245)
        path = QPainterPath()
        path.addRoundedRect(rect, 18, 18)
        p.fillPath(path, bg)
        p.setPen(QPen(QColor(c["border2"]), 1))
        p.drawPath(path)

        inner = rect.adjusted(12, 12, -12, -12)
        accent = QColor(GREEN if self._message.startswith("Sorting") else ACCENT)
        dash = QColor(accent if self._hover else c["faint"])
        pen = QPen(dash, 1.6, Qt.PenStyle.DashLine)
        pen.setDashPattern([4, 4])
        p.setPen(pen)
        if self._hover:
            fill = QColor(accent)
            fill.setAlpha(28)
            p.setBrush(fill)
        p.drawRoundedRect(inner, 12, 12)

        size = 30
        px = icon_pixmap("drop", accent.name() if (self._hover or self._message) else c["muted"], size)
        p.drawPixmap(int(rect.center().x() - size / 2), int(inner.top() + 18), px)
        font = QFont(self.font())
        font.setPixelSize(13)
        font.setWeight(QFont.Weight.DemiBold)
        p.setFont(font)
        p.setPen(QColor(c["text"]))
        title = self._message or ("Release to sort" if self._hover else "Drop files to sort")
        p.drawText(QRectF(inner.left(), inner.top() + 56, inner.width(), 20), Qt.AlignmentFlag.AlignCenter, title)
        font.setPixelSize(11)
        font.setWeight(QFont.Weight.Normal)
        p.setFont(font)
        p.setPen(QColor(c["muted"]))
        p.drawText(QRectF(inner.left(), inner.top() + 76, inner.width(), 18), Qt.AlignmentFlag.AlignCenter,
                   "using your active rules")
        p.drawPixmap(int(self.W - 44), 24, icon_pixmap("x", c["faint"], 14))  # inside the dashed area
