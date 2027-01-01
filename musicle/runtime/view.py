"""One page in one window. Used by the app and by the launcher, so both look and behave the same."""
from pathlib import Path
import base64
import json
import re
from PySide6.QtCore import QFile, QIODevice, Qt, QUrl
from PySide6.QtGui import QColor
from PySide6.QtWebChannel import QWebChannel
from PySide6.QtWebEngineCore import QWebEngineSettings
from PySide6.QtWebEngineWidgets import QWebEngineView
from rpc import Bridge

HERE = Path(__file__).resolve().parent
FONTS = HERE.parent / "fonts"
PLAYER = re.compile(r"https://sketchfab\.com/models/[0-9a-f]{32}/embed(\?[\w=&]*)?$")
FACES = {"Onest": "Onest.woff2", "Martian Mono": "MartianMono.woff2"}


def fonts():
    rows = [f"@font-face{{font-family:'{name}';font-weight:100 900;font-stretch:75% 112.5%;src:url(data:font/woff2;base64,"
            + base64.b64encode((FONTS / file).read_bytes()).decode() + ")}" for name, file in FACES.items()]
    return "document.head.append(Object.assign(document.createElement('style'),{textContent:" + json.dumps("".join(rows)) + "}));"


def script(name):
    channel = QFile(":/qtwebchannel/qwebchannel.js")
    if not channel.open(QIODevice.ReadOnly):
        raise RuntimeError("The Qt channel is missing")
    return ";\n".join([bytes(channel.readAll()).decode(), fonts(), (HERE / "ui" / name).read_text(encoding="utf8")])


class View(QWebEngineView):
    """Shows one bundle. It cannot navigate anywhere, read files or reach the network."""

    def __init__(self, bundle, parent=None):
        super().__init__(parent)
        self.setAcceptDrops(True)
        self.setContextMenuPolicy(Qt.NoContextMenu)
        self.bridge = Bridge(self)
        page = self.page()
        # One thing from outside may be shown in a frame: Sketchfab's player. Frames have no bridge and cannot see the page around them.
        page.navigationRequested.connect(lambda r: None if r.url().toString() == "about:blank" or not r.isMainFrame() and PLAYER.match(r.url().toString()) else r.reject())
        page.setBackgroundColor(QColor("#070809"))
        for flag in (QWebEngineSettings.LocalContentCanAccessRemoteUrls, QWebEngineSettings.LocalContentCanAccessFileUrls):
            page.settings().setAttribute(flag, False)
        self.channel = QWebChannel(self)
        self.channel.registerObject("bridge", self.bridge)
        page.setWebChannel(self.channel)
        self.loadFinished.connect(lambda ok: page.runJavaScript(script(bundle)) if ok else None)
        self.load(QUrl("about:blank"))
