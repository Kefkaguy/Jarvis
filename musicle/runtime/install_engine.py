"""Install a checksum-verified local llama.cpp engine for this PC."""
import hashlib
import shutil
import subprocess
import requests
from assets import PROGRAM

BUILD = "b13681"
SOURCE = f"https://github.com/ggml-org/llama.cpp/releases/download/{BUILD}/"
FILES = {
    f"llama-{BUILD}-bin-win-cuda-13.5-x64.zip": "c4383b2ed45c46bee11f18c73e1c115a832b2da280e70c3e2d894dc15c45f3a1",
    "cudart-llama-bin-win-cuda-13.5-x64.zip": "c2bf4cc202bfbaaa7a0b75f5082457c3811326947bb216059b72839d844e9cba",
}
ENGINE = PROGRAM / "llama"
CPU = {f"llama-{BUILD}-bin-win-cpu-x64.zip": "786bab26212902096b83a302f2cc6b80e45ebde00129965084f0624902338d33"}


def install():
    nvidia = bool(shutil.which("nvidia-smi"))
    variant = BUILD if nvidia else BUILD + "-cpu"
    if ((ENGINE / "llama-server.exe").exists() and (ENGINE / "build.txt").exists()
            and (ENGINE / "build.txt").read_text() == variant):
        return
    fresh = PROGRAM / "llama.part"
    shutil.rmtree(fresh, ignore_errors=True)
    fresh.mkdir(parents=True)
    for name, digest in (FILES if nvidia else CPU).items():
        pack, seen = fresh / name, hashlib.sha256()
        with requests.get(SOURCE + name, stream=True, timeout=90) as r, pack.open("wb") as out:
            r.raise_for_status()
            for block in r.iter_content(1 << 20):
                out.write(block)
                seen.update(block)
        if seen.hexdigest() != digest:
            raise ValueError(name + " did not match its checksum")
        subprocess.run(["tar", "-xf", str(pack), "-C", str(fresh)], check=True)
        pack.unlink()
        print(name, flush=True)
    if not (fresh / "llama-server.exe").exists():
        raise FileNotFoundError("llama-server.exe is missing from the download")
    (fresh / "build.txt").write_text(variant)
    shutil.rmtree(ENGINE, ignore_errors=True)
    fresh.rename(ENGINE)


if __name__ == "__main__":
    install()
