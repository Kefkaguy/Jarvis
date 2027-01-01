"""One microphone stream. Hears his name, or any other he was given, anywhere in a sentence, push-to-talk, and for a few
seconds after each answer anything that is said, without the name.

A small detector runs all the time and reacts at once, then the transcript of the whole sentence settles
whether the name was really said. Words are written down during the pause that ends a sentence, so by the
time it is over they are ready. Audio stays in memory and is dropped when the sentence ends.
"""
from concurrent.futures import ThreadPoolExecutor
from collections import deque
import io
import re
import threading
import time
import wave
import numpy as np
import sounddevice as sd
import called
import sound
from assets import HOME
from called import name_in

EARLY = 3          # blocks of 80 ms: a pause this long starts the transcript
QUIET = 6          # this long ends the sentence
UNSURE = 19        # and this long when the words clearly want to go on
# A sentence does not end on these, or on a comma.
HANGING = set("and or but the a an to of in on at for with from my your this that called named into then about "
              "и а но или в на с к у о об от до для из по за под про со во что чтобы как мой моя это под название "
              "названием потом затем".split())
LONGEST = 250      # 20 s
RECENT = 13        # about one second, in which the name was said


def only_name(text):
    """True when nothing but the name was said."""
    rest = text
    for word in name_in(text):
        rest = rest.replace(word, "")
    return len(re.sub(r"[\W_]+", "", rest)) <= 3


def request_in(text):
    """The sentence without the name it was addressed with, so the name is not read as part of it."""
    for word in name_in(text):
        called = re.escape(word)
        rest = re.sub(rf'^\W*{called}\W+|[\s,«"“]+{called}\W*$|,\s*[«"“]?{called}[»"”]?\s*(?=,)', " ", text, count=1).strip()
        # "Who is Jarvis" is about him, "pause the music, Jarvis" is said to him.
        spoken_to = text.lstrip().startswith(word) or re.search(rf',\s*[«"“]?{called}', text)
        if rest != text and len(rest.split()) > (1 if spoken_to else 2):
            return re.sub(r"\s+,", ",", rest).strip(" «»\"“”,")
    return text


def goes_on(text):
    """True when the words so far cannot be the end of a request."""
    words = re.findall(r"[^\W\d_]+", text.lower())
    return bool(words) and (text.rstrip().endswith((",", "-", "—", ":")) or words[-1] in HANGING)


def as_wav(frames):
    buf = io.BytesIO()
    with wave.open(buf, "wb") as wav:
        wav.setparams((1, 2, 16000, 0, "NONE", "NONE"))
        wav.writeframes(b"".join(frames))
    return buf.getvalue()


class Wake:
    # The strict spotter is trusted by itself. The eager one also catches Russian and unclear
    # speech, and is only believed once the transcript contains the name.
    EARS = (4, 1.6, .19), (16, 2., .08)

    def __init__(self):
        from openwakeword import Model
        # A detector made for his first name alone. It has nothing to say about the others.
        self.model = Model(wakeword_models=["hey_jarvis"], inference_framework="onnx") if any(r["text"] == called.FIRST["text"] for r in called.active()) else None
        file = called.write()
        self.strict, self.eager = (self.spotter(HOME / "wake", *how, file) for how in self.EARS)
        self.reset()

    @staticmethod
    def spotter(root, paths, score, threshold, file):
        import sherpa_onnx
        return sherpa_onnx.KeywordSpotter(
            tokens=str(root/"tokens.txt"), encoder=str(root/"encoder"),
            decoder=str(root/"decoder"), joiner=str(root/"joiner"),
            keywords_file=str(file), num_threads=1, max_active_paths=paths,
            keywords_score=score, keywords_threshold=threshold, num_trailing_blanks=0)

    def reset(self):
        if self.model:
            self.model.reset()
        self.streams = [(kws, kws.create_stream()) for kws in (self.strict, self.eager)]

    def detect(self, x):
        """'sure', 'maybe' or None."""
        samples = x.astype(np.float32)/32768
        found = []
        for kws, stream in self.streams:
            stream.accept_waveform(16000, samples)
            hit = False
            while kws.is_ready(stream):
                kws.decode_stream(stream)
                if kws.get_result(stream):
                    hit = True
                    kws.reset_stream(stream)
            found.append(hit)
        if self.model and self.model.predict(x)["hey_jarvis"] >= .38 or found[0]:
            return "sure"
        return "maybe" if found[1] else None


class Listener(threading.Thread):
    """Sends listen, audio (wav, how sure, transcript or None), overheard (wav, open), timeout and error."""

    def __init__(self, send, blocked, once=False, following=lambda: True, output_active=lambda: False,
                 overhear=lambda: False, echo=lambda: False, hear=None, device="", live=lambda: False):
        super().__init__(daemon=True)
        self.send, self.blocked, self.once = send, blocked, once
        self.following = following
        self.output_active = output_active
        self.overhear = overhear
        self.echo = echo
        self.hear = hear
        self.live = live        # whether their words are wanted while they are still being spoken
        self.device = device or None    # part of a device name, or whatever Windows uses
        self.bands = []
        self.open_until = 0.    # no name needed before this moment
        self.writer = ThreadPoolExecutor(1, thread_name_prefix="writer")
        self.whisper = ThreadPoolExecutor(1, thread_name_prefix="whisper")
        self.stop = threading.Event()
        self.follow = threading.Event()
        self.finish = threading.Event()
        self.level = 0
        self.ready = False
        self.born = time.monotonic()
        if once:
            self.follow.set()

    def sofar(self, wav, _):
        try:
            self.send("partial", self.hear(wav)[0])
        except Exception:       # only a look ahead, the sentence itself is heard at its end
            pass

    def stay_open(self, seconds):
        self.open_until = time.monotonic() + seconds

    def is_open(self):
        return time.monotonic() < self.open_until

    def open_microphone(self):
        rate, device = 16000, self.device
        if device and not any(d["name"] == device and d["max_input_channels"] for d in sd.query_devices()):
            device = None       # unplugged, so the standard one takes over
        try:
            sd.check_input_settings(device=device, samplerate=rate, channels=1, dtype="int16")
        except sd.PortAudioError:
            rate = int(sd.query_devices(device, "input")["default_samplerate"])
        return sd.RawInputStream(device=device, samplerate=rate, blocksize=round(rate*.08), channels=1, dtype="int16"), rate

    def run(self):
        try:
            from openwakeword import VAD
            detector = None if self.once else Wake()
            vad = VAD()
            try:
                microphone, rate = self.open_microphone()
            except sd.PortAudioError:
                # The device list is read once. Read it again, the headset may have changed.
                if self.output_active():
                    raise
                sd._terminate()
                sd._initialize()
                microphone, rate = self.open_microphone()
            if rate != 16000:
                from scipy.signal import resample_poly
            with microphone as stream:
                self.ready = True
                before = deque(maxlen=6)   # the moment before speech starts
                mode, frames, cooldown = "idle", [], 0
                voiced = silence = elapsed = lead = 0
                older = []
                sure, early, window = "", None, 0.
                partial, told = None, 0
                while not self.stop.is_set():
                    block, _ = stream.read(round(rate*.08))
                    if self.blocked():
                        if mode != "idle":
                            self.send("timeout", None)
                        cooldown = 3
                        mode, frames = "idle", []
                        voiced = silence = 0
                        before.clear()
                        self.level = 0
                        continue
                    if cooldown:
                        cooldown -= 1
                        if not cooldown:
                            if detector:
                                detector.reset()
                            vad.reset_states()
                        continue
                    x = np.frombuffer(block, dtype="<i2")
                    if rate != 16000:
                        x = resample_poly(x.astype("f"), 16000, rate)[:1280].clip(-32768, 32767).astype("<i2")
                    pcm = x.tobytes()
                    level = min(1, float(np.std(x)) / 2800)
                    speech = vad.predict(x, frame_size=640) > .42 and level > .012

                    if mode == "idle":
                        if self.follow.is_set() and self.following():
                            self.follow.clear()
                            self.finish.clear()
                            mode, frames, early = "follow", [*before, pcm], None
                            voiced = silence = elapsed = 0
                            self.send("listen", None)
                            continue
                        if window != self.open_until:
                            # His own last words must not count as the start of an answer.
                            window = self.open_until
                            if self.is_open():
                                frames, voiced, silence = [], 0, 0
                                before.clear()
                        # Keep the sentence being said, so words before the name are not lost.
                        if frames or speech:
                            if not frames:
                                frames, voiced, silence = list(before), 0, 0
                            frames.append(pcm)
                            voiced += speech
                            silence = 0 if speech else silence + 1
                        else:
                            before.append(pcm)
                        heard = detector.detect(x) if detector else None
                        if heard and self.echo():
                            heard = None
                        if heard:
                            playing = self.output_active()
                            # With sound on, older audio is mostly the song.
                            # Only the name itself is kept, the words after it come without music, because it is muted now.
                            older = frames[-44:-RECENT] if playing else []
                            frames = frames[-RECENT:] if playing else frames or [*before, pcm]
                            # "Turn it down, Jarvis" is complete. "Jarvis" alone may go on.
                            lead = min(voiced, len(frames))
                            mode, sure = "wake", heard
                            voiced = silence = elapsed = 0
                            early = None
                            self.finish.clear()
                            self.send("listen", None)
                        elif voiced >= 3 and self.is_open() and not self.output_active():
                            # The microphone is still open from the last answer: this is for him.
                            mode, sure, early = "follow", "follow", None
                            elapsed = len(frames)
                            self.finish.clear()
                            self.send("listen", None)
                        elif frames and silence >= QUIET:
                            # Over music only the open moments count, the player must not stop for a lyric.
                            if voiced >= 3 and (self.is_open() or not self.output_active()) and self.overhear():
                                self.send("overheard", (as_wav(frames), self.is_open()))
                            frames, voiced, silence = [], 0, 0
                            before.clear()
                        elif len(frames) > LONGEST:
                            frames = frames[-LONGEST//2:]
                        continue

                    frames.append(pcm)
                    elapsed += 1
                    self.level, self.bands = level, sound.bands(x, 16000)
                    if detector and mode == "wake" and sure != "sure" and detector.detect(x) == "sure":
                        sure = "sure"
                    if speech:
                        voiced += 1
                        silence = 0
                    else:
                        silence += 1
                    if mode == "follow" and not voiced:
                        frames = frames[-5:]
                    # A reading of what there is so far, one at a time. In a pause the real one is about to come, and it goes first.
                    if speech and voiced >= 8 and self.hear and elapsed - told >= 10 and (partial is None or partial.done()) and self.live():
                        told = elapsed
                        partial = self.whisper.submit(self.sofar, as_wav(older + frames), told)
                    complete = voiced >= 3 or mode == "wake" and lead > 14
                    if speech:
                        early = None
                    elif silence == EARLY and complete and self.hear:
                        early = self.writer.submit(self.hear, as_wav(older + frames if mode == "wake" and voiced < 3 else frames))
                    ending = QUIET
                    if early is not None and early.done() and not early.exception() and goes_on(early.result()[0]):
                        ending = UNSURE
                    if not self.finish.is_set():
                        if mode == "wake":
                            wait = ending if complete else 20
                            if silence < wait and len(frames) < LONGEST + 80:
                                continue
                        else:
                            if voiced >= 2 and silence < ending and elapsed < 330:
                                continue
                            if voiced < 2 and elapsed < 72:
                                continue
                    if mode == "follow" and voiced < 2:
                        self.send("timeout", None)
                    else:
                        if mode == "wake" and older and voiced < 3:      # "turn it down, Jarvis": the wish came before the name
                            frames = older + frames
                        self.send("audio", (as_wav(frames), sure if mode == "wake" else "follow", early))
                    told = 0
                    mode, frames, cooldown, early = "idle", [], 1, None
                    voiced = silence = 0
                    before.clear()
                    self.level = 0
                    if self.once:
                        return
        except Exception as exc:
            self.send("error", str(exc))
        finally:
            self.ready = False
