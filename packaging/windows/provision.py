"""Run individual, resumable stages from the Windows setup wizard."""
from pathlib import Path
import hashlib
import os
import shutil
import subprocess
import sys
import tempfile
import traceback
import zipfile

HERE = Path(__file__).resolve().parent
NODE = "node-v24.12.0-win-x64"
DIGEST = "9c125f61ae947b52e779095830f9cac267846a043ef7192183c84016aaad2812"


def run(*args):
    print("Running", Path(args[0]).name, *args[1:], flush=True)
    subprocess.run(args, stdout=sys.stdout, stderr=sys.stdout, check=True,
                   cwd=HERE, creationflags=subprocess.CREATE_NO_WINDOW)


def node(media):
    """Use a private Node and the shipped lockfile. No global npm configuration or package scripts."""
    import requests
    media.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory(dir=HERE) as tmp:
        archive = Path(tmp) / "node.zip"
        digest = hashlib.sha256()
        with requests.get("https://nodejs.org/dist/v24.12.0/" + NODE + ".zip",
                          timeout=90, stream=True) as res, archive.open("wb") as f:
            res.raise_for_status()
            for block in res.iter_content(1024 * 1024):
                digest.update(block)
                f.write(block)
        if digest.hexdigest() != DIGEST:
            raise ValueError("Node download failed verification")
        with zipfile.ZipFile(archive) as pack:
            for item in pack.infolist():
                if item.filename.startswith(NODE + "/node_modules/npm/") and not item.filename.lower().endswith((".htm", ".html")):
                    pack.extract(item, tmp)
            for name in ("node.exe", "LICENSE"):
                with pack.open(NODE + "/" + name) as src, (media / name).open("wb") as dest:
                    shutil.copyfileobj(src, dest)
        for name in ("package.json", "package-lock.json"):
            shutil.copyfile(HERE / name, media / name)
        run(media / "node.exe", Path(tmp) / NODE / "node_modules/npm/bin/npm-cli.js",
            "ci", "--prefix", media, "--cache", Path(tmp) / "cache",
            "--ignore-scripts", "--no-audit", "--no-fund", "--no-update-notifier")
    run(media / "node.exe", "-e", "require.resolve('youtubei.js',{paths:[process.argv[1]]})", media)


def provision(stage):
    private = Path(sys.prefix).parent
    if Path(sys.prefix).name != "jarvis-runtime":
        raise RuntimeError("Expected the private Musicle Python environment")
    if stage == "dependencies":
        run(HERE / "uv.exe", "--no-config", "--no-progress", "--no-cache", "pip", "install",
            "--python", sys.executable, "--require-hashes", "-r", HERE / "requirements.txt")
        return
    if stage == "media":
        node(private / "musicle")
    if stage == "voices-only":
        run(sys.executable, "-B", "-X", "utf8", HERE / "assets.py", "--voices-only")
        return
    stages = dict(engine=["install_engine"], media=["install_media"], models=["assets"],
                  speech=["voice", "russian", "hearing", "install_wake"], encoder=["encoder"])
    for script in stages[stage]:
        run(sys.executable, "-B", "-X", "utf8", HERE / (script + ".py"))
    if stage == "engine":
        run(private / "llama/llama-server.exe", "--version")


if __name__ == "__main__":
    log = Path(os.environ["LOCALAPPDATA"]) / "DJKefka" / "setup.log"
    log.parent.mkdir(parents=True, exist_ok=True)
    os.environ["PYTHONUTF8"] = "1"
    os.environ.pop("PYTHONPATH", None)
    with log.open("a", encoding="utf8", buffering=1) as output:
        sys.stdout = sys.stderr = output
        try:
            provision(sys.argv[1])
        except Exception:
            traceback.print_exc()
            sys.exit(1)
