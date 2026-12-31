"""The launcher. Installs Jarvis the first time, and looks after him from then on.

    launcher.py             opens Jarvis at once when everything is there, otherwise the installation
    launcher.py --manage    always shows the launcher
    launcher.py --restore NAME [--app]   goes back to a backup after Jarvis has closed
It only needs PySide6, requests and psutil. Everything else is what it installs.
"""
from pathlib import Path
import ctypes
import logging
import sys
import time
from PySide6.QtCore import Qt, QTimer
from PySide6.QtGui import QIcon
from PySide6.QtNetwork import QLocalServer, QLocalSocket
from PySide6.QtWidgets import QApplication, QMainWindow, QMessageBox, QSizeGrip
from assets import HOME
from files import Files, spawn
from models_admin import Models, ready
from native_style import STYLE
from rpc import Problem, method
from updates import Updates
from view import View
from you import Meeting

ICON = Path(__file__).resolve().parents[1] / "Musicle.ico"
NAME = "KefCore.Jarvis.Launcher"
APP = "KefCore.Musicle"       # the name Jarvis answers to, see shell.py


def ring(name, word, wait=400):
    link = QLocalSocket()
    link.connectToServer(name)
    if not link.waitForConnected(wait):
        return False
    link.write(word.encode())
    link.waitForBytesWritten(1000)
    link.disconnectFromServer()
    return True


def leave_first(timeout=25):
    """Ask a running Jarvis to close and wait until he has."""
    if not ring(APP, "quit"):
        return
    until = time.monotonic() + timeout
    while time.monotonic() < until:
        time.sleep(.4)
        kernel = ctypes.WinDLL("kernel32")
        kernel.OpenMutexW.restype = ctypes.c_void_p
        handle = kernel.OpenMutexW(0x100000, False, "KefCore.Musicle.Running")
        if not handle:
            return time.sleep(1)
        kernel.CloseHandle(ctypes.c_void_p(handle))
    raise Problem("Jarvis is still open.", "Right-click his icon in the tray and choose Quit, then try again.")


class Calls(Files, Meeting):
    @method
    def launch(self):
        if not ready():
            raise Problem("Something is still missing.", "Install the missing components first.")
        spawn("desktop.py")
        # The window makes room when Jarvis can be seen, not before.
        until = time.monotonic() + 40
        while time.monotonic() < until:
            time.sleep(.4)
            if ring_quietly():
                self.w.view.bridge.later(lambda: QTimer.singleShot(900, self.w.finish))
                return True
        raise Problem("Jarvis did not open.", "Run the diagnostics, they show which part is to blame.")


def ring_quietly():
    link = QLocalSocket()
    link.connectToServer(APP)
    there = link.waitForConnected(200)
    link.abort()
    return there


class Launcher(QMainWindow):
    def __init__(self):
        super().__init__()
        self.setWindowTitle("Jarvis Launcher")
        self.setWindowIcon(QIcon(str(ICON)))
        self.setWindowFlags(Qt.Window | Qt.FramelessWindowHint | Qt.WindowMinMaxButtonsHint)
        self.resize(1240, 800)
        self.setMinimumSize(980, 660)
        self.view = View("launcher.js", self)
        self.setCentralWidget(self.view)
        bridge = self.view.bridge
        self.models = Models(bridge.emit)
        for prefix, service in (("app", Calls(self)), ("models", self.models), ("updates", Updates(bridge.emit, leave_first))):
            bridge.service(prefix, service)
        self.grip = QSizeGrip(self)
        self.asked = False

    def maximize(self):
        self.showNormal() if self.isMaximized() else self.showMaximized()

    def resizeEvent(self, event):
        super().resizeEvent(event)
        self.grip.move(self.width() - 18, self.height() - 18)
        self.grip.raise_()

    def bring_up(self):
        self.showNormal()
        self.raise_()
        self.activateWindow()

    def finish(self):
        self.asked = True
        self.close()

    def closeEvent(self, event):
        if not self.asked and self.models.manager.busy():
            box = QMessageBox(QMessageBox.Question, "Jarvis", "The installation is still running.\nIt continues where it stopped the next time you open the launcher.",
                              QMessageBox.NoButton, self)
            go = box.addButton("Close anyway", QMessageBox.AcceptRole)
            box.addButton("Keep installing", QMessageBox.RejectRole)
            box.exec()
            if box.clickedButton() is not go:
                return event.ignore()
        self.view.bridge.closed = True
        self.models.close()
        event.accept()
        QApplication.quit()


def restore(name, app):
    leave_first()
    Updates(lambda *_: None).restore(name, app)
    spawn("desktop.py")


def main():
    ctypes.windll.shell32.SetCurrentProcessExplicitAppUserModelID(NAME)
    app = QApplication(sys.argv)
    app.setStyleSheet(STYLE)
    if "--restore" in sys.argv:
        try:
            restore(sys.argv[sys.argv.index("--restore") + 1], "--app" in sys.argv)
        except Problem as problem:
            QMessageBox.warning(None, "Jarvis", f"{problem.message}\n{problem.hint}")
        return 0
    if "--manage" not in sys.argv and (ring(APP, "show") or ready()):
        if not ring_quietly():
            spawn("desktop.py")
        return 0
    if ring(NAME, "show"):
        return 0
    window = Launcher()
    server = QLocalServer()
    QLocalServer.removeServer(NAME)
    server.listen(NAME)
    server.newConnection.connect(window.bring_up)
    window.show()
    ctypes.windll.dwmapi.DwmSetWindowAttribute(int(window.winId()), 20, ctypes.byref(ctypes.c_int(1)), 4)
    return app.exec()


if __name__ == "__main__":
    HOME.mkdir(parents=True, exist_ok=True)
    with (HOME / "launcher.log").open("a", encoding="utf8", buffering=1) as log:
        sys.stdout = sys.stderr = log
        logging.basicConfig(stream=log, level=logging.WARNING, format="%(asctime)s %(name)s %(message)s")
        try:
            sys.exit(main())
        except Exception as error:
            import traceback
            traceback.print_exc()
            ctypes.windll.user32.MessageBoxW(None, f"{error}\n\nDetails: {HOME / 'launcher.log'}", "The Jarvis launcher could not start", 0x10)
            raise
