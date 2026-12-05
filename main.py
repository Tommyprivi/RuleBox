"""RuleBox entry point.

    python main.py              show the window
    python main.py --minimized  start hidden in the system tray
"""
from __future__ import annotations

import logging
import sys
from logging.handlers import RotatingFileHandler


def setup_logging() -> None:
    from rulebox.core.platform import app_data_dir

    handler = RotatingFileHandler(app_data_dir() / "rulebox.log", maxBytes=1_000_000, backupCount=3,
                                  encoding="utf-8")
    handler.setFormatter(logging.Formatter("%(asctime)s %(levelname)s %(name)s: %(message)s"))
    logging.basicConfig(level=logging.INFO, handlers=[handler])


def main() -> int:
    setup_logging()

    if sys.platform == "win32":  # own taskbar icon instead of the generic Python one
        import ctypes

        ctypes.windll.shell32.SetCurrentProcessExplicitAppUserModelID("RuleBox.App")

    from PySide6.QtCore import Qt
    from PySide6.QtNetwork import QLocalServer, QLocalSocket
    from PySide6.QtWidgets import QApplication

    from rulebox import APP_ID, APP_NAME
    from rulebox.core.config import ConfigStore
    from rulebox.core.engine import Engine, ProcessedState
    from rulebox.core.history import History
    from rulebox.core.watcher import FolderWatcher
    from rulebox.ui.context import AppContext, Signals
    from rulebox.ui.kit import app_icon, theme, ui_font

    QApplication.setHighDpiScaleFactorRoundingPolicy(Qt.HighDpiScaleFactorRoundingPolicy.PassThrough)
    app = QApplication(sys.argv)
    app.setApplicationName(APP_NAME)
    app.setApplicationDisplayName(APP_NAME)
    app.setDesktopFileName("rulebox")  # Linux: matches rulebox.desktop for the right icon
    app.setWindowIcon(app_icon())
    app.setQuitOnLastWindowClosed(False)  # keep running in the tray
    app.setStyle("Fusion")                # identical, predictable look on Windows, macOS and Linux
    app.setFont(ui_font())

    # Single instance: if RuleBox is already running, bring its window forward and exit.
    probe = QLocalSocket()
    probe.connectToServer(APP_ID)
    if probe.waitForConnected(300):
        probe.write(b"show")
        probe.flush()
        probe.waitForBytesWritten(300)
        return 0
    QLocalServer.removeServer(APP_ID)
    server = QLocalServer()
    server.listen(APP_ID)

    store = ConfigStore()
    theme.apply(store.setting("theme") or "dark")

    from rulebox.ui.main_window import MainWindow

    history = History()
    engine = Engine(history, ProcessedState())
    signals = Signals()
    watcher = FolderWatcher(store, engine, lambda level, msg: signals.event.emit(level, msg))
    ctx = AppContext(store, history, engine, watcher, signals)

    window = MainWindow(ctx)
    server.newConnection.connect(lambda: (server.nextPendingConnection(), window.show_window()))
    if store.setting("theme") == "system":  # follow live OS theme switches
        app.styleHints().colorSchemeChanged.connect(lambda _s: theme.apply("system"))

    watcher.start()
    if "--minimized" not in sys.argv and not store.setting("start_minimized"):
        window.show()

    code = app.exec()
    watcher.stop()
    return code


if __name__ == "__main__":
    try:
        sys.exit(main())
    except Exception:
        logging.exception("Fatal error")
        raise
