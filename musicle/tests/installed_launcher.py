"""Run by build-installer.ps1 with the packaged Python: opens the installed launcher beside the screen and reads its page."""
from pathlib import Path
import os
import sys
import time

root = Path(sys.argv[1])
os.environ["QTWEBENGINE_CHROMIUM_FLAGS"] = "--disable-features=CalculateNativeWinOcclusion"
sys.path.insert(0, str(root / "musicle/runtime"))
from PySide6.QtCore import Qt
from PySide6.QtWidgets import QApplication
import assets
import launcher

assert assets.PACKAGED and assets.PROGRAM == root / "JarvisRuntime", (assets.PACKAGED, assets.PROGRAM)
assert not launcher.ready(), "A bare installation must not call itself ready"
app = QApplication([])
window = launcher.Launcher()
window.setWindowFlag(Qt.Tool)
window.setAttribute(Qt.WA_ShowWithoutActivating)
window.move(-3000, 40)
window.show()
seen = []
until = time.monotonic() + 30
while time.monotonic() < until and "This PC" not in " ".join(seen[-1:]):
    app.processEvents()
    time.sleep(.02)
    if not seen or time.monotonic() % .5 < .03:
        window.view.page().runJavaScript("document.body.innerText", lambda text: seen.append(text or ""))
if len(sys.argv) > 2:
    until = time.monotonic() + 3
    while time.monotonic() < until:
        app.processEvents()
    window.view.grab().save(sys.argv[2])
parts = window.models.overview()["parts"]
window.asked = True
window.close()
assert "This PC" in seen[-1], seen[-1][:400]
assert not any(p["installed"] for p in parts), [p["id"] for p in parts if p["installed"]]
print("The installed launcher starts and knows that", len(parts), "parts are missing.")
