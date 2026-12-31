"""Optional local conversational and English speech models."""

import requests, hashlib, os, sys
from pathlib import Path

HOME = (
    Path(os.getenv("DJK_HOME", Path(os.environ["LOCALAPPDATA"]) / "DJKefka")) / "dj-api"
)
# The Windows package owns its binaries. The data folder survives upgrades and uninstall.
PACKAGED = Path(sys.prefix).name == "jarvis-runtime"
PROGRAM = Path(sys.prefix).parent if PACKAGED else HOME.parent
if PACKAGED:
    os.environ["DJK_MEDIA_DIR"] = str(PROGRAM / "musicle")
K = "https://github.com/thewh1teagle/kokoro-onnx/releases/download/model-files-v1.0/"
MODEL = "Qwen3.5-9B-Q4_K_M.gguf"
EYES = "Qwen3.5-9B-mmproj-F16.gguf"  # lets the same model look at the screen
POINTER = "UI-Venus-1.5-2B.Q4_K_M.gguf"  # finds buttons without words
POINTER_EYES = "UI-Venus-1.5-2B.mmproj-Q8_0.gguf"
VENUS = "https://huggingface.co/mradermacher/UI-Venus-1.5-2B-GGUF/resolve/bce3aba5c3c00c260c690092a0cbb60ab8a8df4c/"
if __name__ == "__main__":
    HOME.mkdir(parents=True, exist_ok=True)
    for name, base, digest in [
        (
            "voices-v1.0.bin",
            K,
            "bca610b8308e8d99f32e6fe4197e7ec01679264efed0cac9140fe9c29f1fbf7d",
        ),
        (
            "kokoro-v1.0.int8.onnx",
            K,
            "6e742170d309016e5891a994e1ce1559c702a2ccd0075e67ef7157974f6406cb",
        ),
        (
            MODEL,
            "https://huggingface.co/unsloth/Qwen3.5-9B-GGUF/resolve/main/",
            "03b74727a860a56338e042c4420bb3f04b2fec5734175f4cb9fa853daf52b7e8",
        ),
        (
            EYES,
            "https://huggingface.co/unsloth/Qwen3.5-9B-GGUF/resolve/main/mmproj-F16.gguf",
            "f70dc3509053962b0d0d3ee8a7eacebf5d60aa560cad78254ae8698516ae029f",
        ),
        (POINTER, VENUS + POINTER, "2a149b156108ab40d57fd70180588dc9124d63371c4c3b8e89a58b4af693bcb6"),
        (POINTER_EYES, VENUS + POINTER_EYES, "c266b29e6bcb099390175161d5fc4b83db3950a3bd62c0276ea384e316545aeb"),
    ]:
        if "--voices-only" in sys.argv and name.endswith(".gguf"):
            continue
        dest = HOME / name
        if (
            dest.exists()
            and digest
            and hashlib.file_digest(dest.open("rb"), "sha256").hexdigest() == digest
        ):
            continue
        tmp = HOME / (name + ".part")
        h = hashlib.sha256()
        with requests.get(base if base.endswith(".gguf") else base + name, stream=True, timeout=90) as r:
            r.raise_for_status()
            with tmp.open("wb") as out:
                for b in r.iter_content(1024 * 1024):
                    out.write(b)
                    h.update(b)
        print(name, h.hexdigest(), flush=True)
        if digest and digest != h.hexdigest():
            raise ValueError(name)
        tmp.replace(dest)
