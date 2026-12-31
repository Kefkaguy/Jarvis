"""Local inference paths and model-server settings."""

import os
from pathlib import Path

ROOT = Path(os.getenv("DJK_HOME", Path(os.environ["LOCALAPPDATA"]) / "DJKefka")) / "research" / "v05"
WHISPER = ROOT / "voice" / "41f01f3fe87f28c78e2fbf8b568835947dd65ed9"
MODEL = Path(
    os.getenv(
        "KEFICH_GGUF",
        Path.home()
        / ".cache/huggingface/hub/models--ggml-org--Qwen4-35B-A3B-GGUF/snapshots/a13293c9b6e09d4a3d767b3f5cad8e0b8491eb11/Qwen4-35B-A3B-Q4_K_M-00001-of-00003.gguf",
    )
)


def server_args(port, key):
    return [
        "llama-server",
        "--offline",
        "-m",
        str(MODEL.resolve(strict=True) if "of-" not in MODEL.name else MODEL),
        "--host",
        "127.0.0.1",
        "--port",
        str(port),
        "--api-key",
        key,
        "--alias",
        "kefich",
        "--reasoning",
        "off",
        "--no-warmup",
        "-c",
        "4096",
        "-np",
        "1",
        "-t",
        "4",
        "-fitt",
        "5600",
    ]
