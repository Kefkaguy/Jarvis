"""Offline Piper output and Whisper input. Only the installer downloads voices."""

from functools import lru_cache
import wave, io, os, re, threading, hashlib
from models import ROOT, WHISPER

DIR = ROOT.parent.parent / "dj-api" / "voices"
REV = "496a42ec36e99a5b544de784a102fbbb35b9967d"
VOICES = {"en": "en_GB-northern_english_male-medium", "ru": "ru_RU-dmitri-medium"}
mutex = threading.Lock()
asr_lock = threading.Lock()
HINT = "Jarvis, Джарвис."
LARGE_REVISION = "06f233fe06e710322aca913c1bc4249a0d71fce1"


def large_whisper(install=False):
    from huggingface_hub import snapshot_download
    from pathlib import Path
    names = ["config.json","generation_config.json","model.safetensors",
             "preprocessor_config.json","tokenizer.json","tokenizer_config.json",
             "special_tokens_map.json","normalizer.json","vocab.json","merges.txt","added_tokens.json"]
    try:
        folder = Path(snapshot_download("openai/whisper-large-v3",revision=LARGE_REVISION,
                                        allow_patterns=names,local_files_only=not install,max_workers=2))
        if all((folder/name).is_file() for name in names):
            return folder
    except OSError:
        if install:
            raise
    if install:
        raise RuntimeError("Incomplete Whisper large-v3 installation")
    return None


def install():
    import requests

    DIR.mkdir(exist_ok=True, parents=True)
    for lang, name in VOICES.items():
        country, voice, quality = name.split("-")
        path = f"{lang}/{country}/{voice}/{quality}"
        base = "https://huggingface.co/"
        tree = requests.get(
            base + "api/models/rhasspy/piper-voices/tree/" + REV + "/" + path,
            timeout=30,
        )
        tree.raise_for_status()
        for item in tree.json():
            if item["type"] != "file":
                continue
            filename = item["path"].split("/")[-1]
            if filename not in (name + ".onnx", name + ".onnx.json", "MODEL_CARD"):
                continue
            out = DIR / (name + ".md" if filename == "MODEL_CARD" else filename)
            r = requests.get(
                base + "rhasspy/piper-voices/resolve/" + REV + "/" + item["path"],
                timeout=90,
            )
            r.raise_for_status()
            if "lfs" in item:
                ok = hashlib.sha256(r.content).hexdigest() == item["lfs"]["oid"]
            else:
                ok = (
                    hashlib.sha1(
                        f"blob {len(r.content)}\0".encode() + r.content
                    ).hexdigest()
                    == item["oid"]
                )
            if not ok:
                raise ValueError(filename)
            out.write_bytes(r.content)
        print(name, flush=True)


@lru_cache(2)
def voice(lang):
    from piper_tts import PiperVoice

    return PiperVoice.load(str(DIR / (VOICES[lang] + ".onnx")))


@lru_cache(1)
def studio():
    import numpy as np, onnxruntime as ort
    from kokoro_onnx.tokenizer import Tokenizer
    from assets import HOME

    opt = ort.SessionOptions()
    opt.intra_op_num_threads = 4
    k = ort.InferenceSession(
        str(HOME / "kokoro-v1.0.int8.onnx"),
        sess_options=opt,
        providers=["CPUExecutionProvider"],
    )
    with np.load(HOME / "voices-v1.0.bin") as voices:
        style = (
            0.60 * voices["bm_daniel"]
            + 0.15 * voices["bm_lewis"]
            + 0.25 * voices["bm_george"]
        )
    return k, style, Tokenizer()


def assistant_tone(samples, sr):
    """Close, clear diction, light compression and a quiet short digital reflection."""
    import numpy as np
    from scipy.signal import butter, sosfilt, resample_poly

    x = resample_poly(samples.reshape(-1), 101, 100)
    x = sosfilt(butter(2, 82, fs=sr, btype="highpass", output="sos"), x)
    x += 0.32 * sosfilt(
        butter(2, [1650, 4250], fs=sr, btype="bandpass", output="sos"), x
    )
    x = np.tanh(1.8 * x)
    y = x.copy()
    for ms, gain in [(13, 0.075), (24, -0.042), (41, 0.022)]:
        n = int(sr * ms / 1000)
        y[n:] += gain * x[:-n]
    return 0.88 * y / max(0.4, np.abs(y).max())


def english_phonemes(text, tokenizer):
    sounds = tokenizer.phonemize(text, lang="en-gb")
    if re.search(r"\bsir\b", text, re.IGNORECASE):
        # Keep the natural stress. Add the R only when en-gb omitted it before a pause or consonant.
        sounds = re.sub(r"(?<!\w)sˌɜː(?!\w)", "sˌɜːɹ", sounds)
    return sounds


def say(text):
    from piper_tts import SynthesisConfig

    lang = (
        "ru"
        if len(re.findall("[а-яА-Я]", text)) > len(re.findall("[A-Za-z]", text))
        else "en"
    )
    stream = io.BytesIO()
    if lang == "en":
        import numpy as np
        import logging
        import f5_voice
        if f5_voice.available():
            try:
                with mutex:
                    return f5_voice.synthesize(text[:450])
            except Exception as exc:
                logging.warning("F5 unavailable, using local British voice: %s", exc)

        try:
            with mutex:
                k, style, tokenizer = studio()
                tokens = tokenizer.tokenize(english_phonemes(text[:450], tokenizer))[:510]
                samples = k.run(
                    None,
                    dict(
                        tokens=[[0, *tokens, 0]],
                        style=style[len(tokens)],
                        speed=np.array([0.99], np.float32),
                    ),
                )[0]
                sr = 24000
                samples = assistant_tone(samples, sr)
            with wave.open(stream, "wb") as f:
                f.setparams((1, 2, sr, 0, "NONE", "NONE"))
                f.writeframes((np.clip(samples, -1, 1) * 32767).astype("<i2").tobytes())
            return stream.getvalue()
        except Exception as e:
            logging.warning("Using Piper fallback: %s", e)
            stream = io.BytesIO()
    if lang == "ru":
        import logging
        import numpy as np
        import russian
        try:
            with mutex:
                samples = russian.finish(russian.speak(text[:900]))
            with wave.open(stream, "wb") as f:
                f.setparams((1, 2, russian.RATE, 0, "NONE", "NONE"))
                f.writeframes((np.clip(samples, -1, 1) * 32767).astype("<i2").tobytes())
            return stream.getvalue()
        except Exception as e:
            logging.warning("Using the older Russian voice: %s", e)
            stream = io.BytesIO()
    raw = io.BytesIO()
    with mutex, wave.open(raw, "wb") as f:
        voice(lang).synthesize_wav(
            text[:600],
            f,
            SynthesisConfig(
                length_scale=1.04,
                noise_scale=0.42,
                noise_w_scale=0.52,
                sentence_silence=0.12,
            ),
        )
    # The same finish as the English voice, so both languages sound like one assistant.
    import numpy as np
    raw.seek(0)
    with wave.open(raw) as f:
        sr = f.getframerate()
        samples = np.frombuffer(f.readframes(f.getnframes()), "<i2").astype("f") / 32768
    samples = assistant_tone(samples, sr)
    with wave.open(stream, "wb") as f:
        f.setparams((1, 2, sr, 0, "NONE", "NONE"))
        f.writeframes((np.clip(samples, -1, 1) * 32767).astype("<i2").tobytes())
    return stream.getvalue()


@lru_cache(1)
def whisper():
    import torch
    from transformers import WhisperProcessor, WhisperForConditionalGeneration

    free=torch.cuda.mem_get_info()[0] if torch.cuda.is_available() else 0
    choices=[]
    # Turbo hears about as well as the full model in a third of the time and half the memory.
    if os.getenv("DJK_WHISPER")=="large" and free>5_000_000_000 and (full:=large_whisper()):
        choices.append((full,"cuda"))
    if free>1_900_000_000:  # Turbo peaks near 1.7 GB and is over ten times faster than CPU.
        choices.append((WHISPER,"cuda"))
    choices.append((WHISPER,"cpu"))
    for path,device in choices:
        try:
            model=WhisperForConditionalGeneration.from_pretrained(
                path,local_files_only=True,use_safetensors=True,
                torch_dtype=torch.float16 if device=="cuda" else torch.float32,
            ).to(device).eval()
            model.generation_config.forced_decoder_ids=None
            return model,WhisperProcessor.from_pretrained(path,local_files_only=True)
        except torch.cuda.OutOfMemoryError:
            torch.cuda.empty_cache()


def warm_asr():
    import hearing
    if hearing.available():
        return hearing.warm()
    with asr_lock:
        whisper()


@lru_cache(80)
def _spoken(text, voice):
    return say(text)


def spoken(text):
    """Short answers come up again and again, so their sound is kept."""
    import russian
    return _spoken(text, russian.chosen()) if len(text) < 60 else say(text)


def transcribe(raw, names=""):
    """(text, another reading of it or "")."""
    import hearing
    return hearing.hear(raw, names) if hearing.available() else (whispered(raw), "")


def whispered(raw, named=True):
    import torch, numpy as np
    from scipy.signal import resample_poly

    try:
        with wave.open(io.BytesIO(raw), "rb") as f:
            sr = f.getframerate()
            if (
                f.getsampwidth() != 2
                or f.getnchannels() not in (1, 2)
                or sr not in (8000, 16000, 22050, 24000, 32000, 44100, 48000)
                or not 0.25 <= f.getnframes() / sr <= 30
            ):
                raise ValueError("Unsupported WAV")
            x = (
                np.frombuffer(f.readframes(f.getnframes()), "<i2")
                .reshape(-1, f.getnchannels())
                .mean(1)
                / 32768
            )
    except (wave.Error, EOFError, ValueError) as e:
        raise ValueError("Use 0.25 to 30 seconds of 16-bit PCM WAV") from e
    if len(x) < sr / 4 or np.mean(x * x) < 1e-7:
        raise ValueError("No audible input")
    x = resample_poly(x, 16000, sr).astype("f")
    x -= x.mean()
    x *= min(8., .85/max(float(np.abs(x).max()),1.e-5))
    with asr_lock, torch.inference_mode():
        model, proc = whisper()
        batch = proc(
            x, sampling_rate=16000, return_tensors="pt", return_attention_mask=True
        )

        def hear(hint):
            ids = model.generate(
                batch.input_features.to(model.device, model.dtype),
                prompt_ids=proc.get_prompt_ids(hint, return_tensors="pt").to(model.device) if hint else None,
                attention_mask=batch.attention_mask.to(model.device),
                task="transcribe",
                num_beams=3 if model.device.type=="cuda" else 1,
                condition_on_prev_tokens=False,
                do_sample=False,
                max_new_tokens=150,
            )
            return proc.decode(ids[0], skip_special_tokens=True).strip()

        # The hint helps with the name inside a sentence, but can swallow it at the start, garbles
        # other words and misleads on very short clips. It is only a second opinion on the name.
        text = hear(None)
        if named and len(x) > 35000:
            from listener import name_in
            if not name_in(text) and name_in(hinted := hear(HINT)):
                text = hinted
        if not text:
            raise ValueError("No words detected")
        return text


if __name__ == "__main__":
    install()
