"""Install Windows media runtime outside the source tree."""

import hashlib, subprocess, requests, shutil
from assets import PACKAGED, PROGRAM
from pathlib import Path

ROOT = Path(__file__).parent
MEDIA = PROGRAM / "musicle"
if __name__ == "__main__":
    MEDIA.mkdir(exist_ok=True, parents=True)
    url = "https://github.com/shinchiro/mpv-winbuild-cmake/releases/download/20261210/mpv-dev-x86_64-20261210-git-afd386480c.7z"
    if not (MEDIA / "libmpv-2.dll").exists():
        pack = MEDIA / "runtime.7z"
        r = requests.get(url, timeout=100)
        r.raise_for_status()
        if (
            hashlib.sha256(r.content).hexdigest()
            != "9f7cb0c52e4e1297aa5ab2e33fe59273b81646a8d93b9361042d8d4c875d3af5"
        ):
            raise ValueError("Media checksum")
        pack.write_bytes(r.content)
        subprocess.run(
            ["tar", "-xf", str(pack), "-C", str(MEDIA), "libmpv-2.dll"], check=True
        )
        pack.unlink()
    if PACKAGED:
        # The Windows setup installs a private Node and locked radio dependencies.
        raise SystemExit(0)
    subprocess.run(
        [
            shutil.which("npm.cmd"),
            "install",
            "--prefix",
            str(MEDIA),
            "--ignore-scripts",
            "--no-audit",
            "--no-fund",
            "youtubei.js@18.3.0",
        ],
        check=True,
    )
