"""Native pickers, the clipboard, the browser and starting the other program. Shared by the app and the launcher,
so it only uses what the launcher brings along."""
import base64
from pathlib import Path
import re
import subprocess
import sys
import webbrowser
from PySide6.QtWidgets import QApplication, QFileDialog
from rpc import Problem, method


def spawn(script, *args):
    python = Path(sys.executable).with_name("pythonw.exe")
    subprocess.Popen([str(python), "-B", "-X", "utf8", str(Path(__file__).with_name(script)), *args], creationflags=subprocess.DETACHED_PROCESS)


class Files:
    """Native pickers, the clipboard and the browser. The launcher uses these as well."""

    def __init__(self, window):
        self.w = window

    @method(window=True)
    def window(self, what):
        dict(move=lambda: self.w.windowHandle().startSystemMove(), max=self.w.maximize, min=self.w.showMinimized, close=self.w.close)[what]()

    @method(window=True)
    def copy(self, text):
        QApplication.clipboard().setText(text[:2_000_000])
        return True

    @method
    def browse(self, address):
        if not re.match(r"https?://", address):
            raise Problem("Only web addresses can be opened.")
        return webbrowser.open(address)

    @method(window=True)
    def folder(self):
        return QFileDialog.getExistingDirectory(self.w, "Choose a folder")

    @method(window=True)
    def setup_file(self):
        return QFileDialog.getOpenFileName(self.w, "Choose a Jarvis setup file", "", "Jarvis setup (*.exe)")[0]

    @method(window=True)
    def save(self, name, text="", data=""):
        """Words, or a picture as base64, where the owner says."""
        start = str(Path.home() / "Documents" / name)
        path, _ = QFileDialog.getSaveFileName(self.w, "Save", start)
        if path:
            if data:
                Path(path).write_bytes(base64.b64decode(data))
            else:
                Path(path).write_text(text, encoding="utf8")
        return path

    @method
    def show_log(self):
        from downloads import LOG
        if not LOG.exists():
            raise Problem("Nothing has been logged yet.")
        subprocess.Popen(["notepad.exe", str(LOG)])
        return True
