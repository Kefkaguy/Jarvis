"""Personal-use, gated F5 voice. Keep its dependencies outside the music runtime."""
import sys
import os
import base64
import json
from pathlib import Path

HOME = Path(os.environ["LOCALAPPDATA"]) / "DJKefka"
DIR = HOME / "dj-api/voices/f5"
REF = DIR / "reference/jarvis_ref_synthetic.wav"
CKPT = DIR / "checkpoints/jarvis-f5tts-v1-ft-u0800.safetensors"
REFERENCE = ("Good evening, sir. All systems are online, and the workshop is ready for you. "
             "Shall I prepare a cup of tea while you review the overnight reports?")
worker = None


def available():
    return REF.is_file() and CKPT.is_file()


def synthesize(text):
    import subprocess
    global worker
    if not worker or worker.poll() is not None:
        worker = subprocess.Popen([sys.executable, "-B", "-X", "utf8", __file__],
                                  stdin=subprocess.PIPE, stdout=subprocess.PIPE,
                                  creationflags=subprocess.CREATE_NO_WINDOW)
    worker.stdin.write(json.dumps(text).encode() + b"\n")
    worker.stdin.flush()
    audio = base64.b64decode(worker.stdout.readline(), validate=False)
    if not audio.startswith(b"RIFF"):
        raise RuntimeError("F5 synthesis failed")
    return audio


if __name__ == "__main__":
    pipe = sys.stdout.buffer
    sys.stdout = sys.stderr
    sys.path.insert(0, str(HOME / "f5"))
    import io
    import soundfile as sf
    import torch
    from f5_tts.api import F5TTS
    model = F5TTS(model="F5TTS_v1_Base", ckpt_file=str(CKPT), use_ema=False,
                  device="cuda" if torch.cuda.is_available() else "cpu")
    for line in sys.stdin:
        audio, sr, _ = model.infer(ref_file=str(REF), ref_text=REFERENCE,
                                   gen_text=json.loads(line), seed=0, nfe_step=24)
        buffer = io.BytesIO()
        sf.write(buffer, audio, sr, format="WAV", subtype="PCM_16")
        pipe.write(base64.b64encode(buffer.getvalue()) + b"\n")
        pipe.flush()

