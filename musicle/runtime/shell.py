"""How Musicle lives in Windows: one copy, a tray icon, and starting at sign-in."""
from pathlib import Path
import ctypes
import sys
import winreg
from PySide6.QtGui import QAction, QIcon
from PySide6.QtNetwork import QLocalServer, QLocalSocket
from PySide6.QtWidgets import QMenu, QSystemTrayIcon
from video import ROOT

NAME = "KefCore.Musicle"
RUN = r"Software\Microsoft\Windows\CurrentVersion\Run"


def starts_with_windows():
    try:
        with winreg.OpenKey(winreg.HKEY_CURRENT_USER, RUN) as key:
            return bool(winreg.QueryValueEx(key, "Musicle")[0])
    except OSError:
        return False


def start_with_windows(on):
    with winreg.CreateKey(winreg.HKEY_CURRENT_USER, RUN) as key:
        if on:
            python = Path(sys.executable).with_name("pythonw.exe")
            script = ROOT / "musicle/runtime/desktop.py"
            winreg.SetValueEx(key, "Musicle", 0, winreg.REG_SZ, f'"{python}" -B -X utf8 "{script}" --startup')
        else:
            try:
                winreg.DeleteValue(key, "Musicle")
            except FileNotFoundError:
                pass


def already_running(word):
    """Hands over to the copy that is already open. True when there is one."""
    link = QLocalSocket()
    link.connectToServer(NAME)
    if not link.waitForConnected(400):
        return False
    ctypes.windll.user32.AllowSetForegroundWindow(-1)
    link.write(word.encode())
    link.waitForBytesWritten(1000)
    link.disconnectFromServer()
    return True


def answer_other_copies(show, leave):
    server = QLocalServer()
    server.removeServer(NAME)
    server.listen(NAME)

    def called():
        link = server.nextPendingConnection()

        def read():
            word = bytes(link.readAll())
            if word in (b"show", b"quit"):
                (show if word == b"show" else leave)()

        link.readyRead.connect(read)
        link.disconnected.connect(link.deleteLater)
        if link.bytesAvailable():   # it may have spoken before anyone listened
            read()

    server.newConnection.connect(called)
    return server


def tray(app):
    icon = QSystemTrayIcon(QIcon(str(ROOT / "musicle/Musicle.ico")), app)
    icon.setToolTip("Jarvis")
    menu = QMenu()
    opening = QAction("Open Jarvis", menu, triggered=app.bring_up)
    listening = QAction("Listen for “Jarvis”", menu, checkable=True)
    listening.triggered.connect(lambda _: app.toggle_mic())
    startup = QAction("Start with Windows", menu, checkable=True)
    startup.triggered.connect(start_with_windows)
    menu.addActions([opening, listening, startup])
    menu.addSeparator()
    menu.addAction(QAction("Quit", menu, triggered=app.quit_app))

    def refresh():
        listening.setChecked(bool(app.ear))
        listening.setEnabled(bool(app.api) and not app.onboarding)
        startup.setChecked(starts_with_windows())

    menu.aboutToShow.connect(refresh)
    icon.setContextMenu(menu)
    icon.activated.connect(lambda why: app.bring_up() if why == QSystemTrayIcon.Trigger else None)
    icon.menu = menu
    icon.show()
    return icon
