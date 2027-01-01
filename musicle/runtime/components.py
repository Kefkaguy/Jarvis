"""The installation manifest: every part Jarvis is made of, where it comes from and how it is recognised.

Sizes and checksums are those of the exact files that were tested. A part counts as installed when all of its
files are there at the right size, whoever put them there, so older installs are taken over as they are.
"""
from dataclasses import dataclass, field
from pathlib import Path
import hashlib
import json
import sys
import threading
import time
from assets import EYES, HOME, MODEL, PACKAGED, POINTER, POINTER_EYES, PROGRAM

HERE = Path(__file__).resolve().parent
NOTES = HOME / "components.json"
CACHE = HOME / "downloads"
_writing = threading.Lock()
CATEGORIES = ["Foundation", "Intelligence", "Voice", "Hearing", "Wake word", "Vision", "Memory and music", "Added models"]
HF = "https://huggingface.co/{}/resolve/{}/{}"


@dataclass(frozen=True)
class File:
    url: str
    size: int
    dest: Path
    sha256: str = ""
    git: str = ""       # small text files on Hugging Face only carry a git hash
    keep: bool = True   # archives are removed after unpacking


@dataclass
class Component:
    id: str
    name: str
    category: str
    purpose: str
    version: str
    files: list = field(default_factory=list)
    required: bool = True
    licence: str = ""
    needs: str = ""
    marks: tuple = ()       # files that prove an unpacked part is there
    step: str = ""          # function in setup_steps that finishes it
    test: str = ""          # function in setup_steps that proves it works
    after: tuple = ()       # parts that must be finished first
    space: int = 0          # bytes on disk once unpacked
    personal: bool = False  # licence allows personal use only
    room: int = 0           # GB of video memory a card should have for it. With less it starts switched off in the setup
    model: dict = field(default_factory=dict)

    @property
    def size(self):
        return sum(f.size for f in self.files)


def hub(repo, revision, names, folder):
    """names: (path in the repository, size, sha256 or git hash[, local name])"""
    out = []
    for path, size, digest, *local in names:
        kind = dict(sha256=digest) if len(digest) == 64 else dict(git=digest)
        out.append(File(HF.format(repo, revision, path), size, folder / (local[0] if local else path.split("/")[-1]), **kind))
    return out


def requirements():
    """The hash-locked package list, next to the app in an installed copy."""
    return next((p for p in (HERE / "requirements.txt", HERE.parents[1] / "packaging/windows/requirements.txt") if p.exists()), None)


def package_count():
    path = requirements()
    return sum(1 for line in path.read_text(encoding="utf8").splitlines() if "==" in line and line[:1].isalnum()) if path else 0


def libraries_present():
    """(packages installed at the locked version, packages in the lock)."""
    from importlib.metadata import distributions
    path = requirements()
    if not path:
        return 0, 0
    wanted = {}
    for line in path.read_text(encoding="utf8").splitlines():
        if "==" in line and line[:1].isalnum():
            name, _, version = line.split("\\")[0].split(";")[0].strip().partition("==")
            wanted[name.lower().replace("_", "-").replace(".", "-")] = version.strip()
    have = {}
    for item in distributions(path=[str(Path(sys.prefix) / "Lib/site-packages")]):
        name = item.metadata["Name"]
        if name:
            have[name.lower().replace("_", "-").replace(".", "-")] = item.version
    # A developer copy may carry the graphics build of the same torch version.
    same = lambda a, b: a is not None and a.split("+")[0] == b.split("+")[0]
    return sum(1 for name, version in wanted.items() if same(have.get(name), version)), len(wanted)


def libraries_ready():
    """A developer copy has its own lock with a few newer versions, an installed copy has to match exactly."""
    have, need = libraries_present()
    return bool(need) and (have == need or not PACKAGED and have > .9 * need)


ENGINE_BUILD = "b13681"
ENGINE = f"https://github.com/ggml-org/llama.cpp/releases/download/{ENGINE_BUILD}/"
ENGINES = dict(
    cuda=[(f"llama-{ENGINE_BUILD}-bin-win-cuda-13.5-x64.zip", 229772528, "c4383b2ed45c46bee11f18c73e1c115a832b2da280e70c3e2d894dc15c45f3a1"),
          ("cudart-llama-bin-win-cuda-13.5-x64.zip", 426314199, "c2bf4cc202bfbaaa7a0b75f5082457c3811326947bb216059b72839d844e9cba")],
    vulkan=[(f"llama-{ENGINE_BUILD}-bin-win-vulkan-x64.zip", 31161222, "72d6a5738ddfbd59f6682d13efef675646c78dc7bbb926c0a061e8a4b92b5351")],
    cpu=[(f"llama-{ENGINE_BUILD}-bin-win-cpu-x64.zip", 27768959, "786bab26212902096b83a302f2cc6b80e45ebde00129965084f0624902338d33")])
ENGINE_NAMES = dict(cuda="NVIDIA", vulkan="Vulkan", cpu="processor")


def catalogue(engine="cuda"):
    """Every built-in part, in the order they build on each other."""
    voices, wake, media = HOME / "voices", HOME / "wake", PROGRAM / "musicle"
    own_wake = Path(sys.prefix) / "Lib/site-packages/openwakeword/resources/models"
    kokoro = "https://github.com/thewh1teagle/kokoro-onnx/releases/download/model-files-v1.0/"
    count = package_count()
    parts = [
        Component("libraries", "Core libraries", "Foundation", "The interface, speech and automation libraries Jarvis is built on",
                  f"{count} packages, locked", step="libraries", test="libraries", licence="Various open licences", space=1_900_000_000),
        Component("engine", "Inference engine", "Foundation", f"llama.cpp, runs the language and vision models on the {'graphics card' if engine != 'cpu' else 'processor'}",
                  f"{ENGINE_BUILD} · {ENGINE_NAMES[engine]}", [File(ENGINE + n, s, CACHE / n, d, keep=False) for n, s, d in ENGINES[engine]],
                  marks=(PROGRAM / "llama/llama-server.exe",), step="engine", test="engine", after=("libraries",), licence="MIT",
                  space=850_000_000 if engine == "cuda" else 120_000_000),
        Component("player", "Media player", "Foundation", "libmpv, plays music and video", "2026-12-10",
                  [File("https://github.com/shinchiro/mpv-winbuild-cmake/releases/download/20261210/mpv-dev-x86_64-20261210-git-afd386480c.7z",
                        32156873, CACHE / "mpv.7z", "9f7cb0c52e4e1297aa5ab2e33fe59273b81646a8d93b9361042d8d4c875d3af5", keep=False)],
                  marks=(media / "libmpv-2.dll",), step="player", licence="GPL-2.0", space=115_000_000),
        Component("radio", "Music service", "Foundation", "A private Node runtime that finds songs, radio and videos on YouTube", "Node 24.12",
                  [File("https://nodejs.org/dist/v24.12.0/node-v24.12.0-win-x64.zip", 36361909, CACHE / "node.zip",
                        "9c125f61ae947b52e779095830f9cac267846a043ef7192183c84016aaad2812", keep=False)],
                  marks=(media / "node_modules/youtubei.js/package.json",), step="radio", test="radio", after=("libraries",), licence="MIT",
                  space=130_000_000),
        Component("primary", "Qwen3.5 9B", "Intelligence", "Understands, answers, plans and looks at the screen", "Q4_K_M",
                  hub("unsloth/Qwen3.5-9B-GGUF", "main", [
                      ("Qwen3.5-9B-Q4_K_M.gguf", 5680522464, "03b74727a860a56338e042c4420bb3f04b2fec5734175f4cb9fa853daf52b7e8", MODEL),
                      ("mmproj-F16.gguf", 918166080, "f70dc3509053962b0d0d3ee8a7eacebf5d60aa560cad78254ae8698516ae029f", EYES)], HOME),
                  test="language", after=("engine",), licence="Apache 2.0", needs="8 GB of video memory, or 16 GB of memory",
                  model=dict(repo="unsloth/Qwen3.5-9B-GGUF", quant="Q4_K_M")),
        Component("voice-english", "Jarvis voice", "Voice", "His English voice, a British blend made for Jarvis on Kokoro", "Kokoro v1.0",
                  [File(kokoro + "voices-v1.0.bin", 28214398, HOME / "voices-v1.0.bin", "bca610b8308e8d99f32e6fe4197e7ec01679264efed0cac9140fe9c29f1fbf7d"),
                   File(kokoro + "kokoro-v1.0.int8.onnx", 92361271, HOME / "kokoro-v1.0.int8.onnx", "6e742170d309016e5891a994e1ce1559c702a2ccd0075e67ef7157974f6406cb")],
                  test="voice_english", after=("libraries",), licence="Apache 2.0"),
        Component("voice-russian", "Jarvis voice, Russian", "Voice", "His Russian voice", "Silero v5.6",
                  [File("https://models.silero.ai/models/tts/ru/v5_6_ru.pt", 147664410, voices / "silero_ru_v5_6.pt",
                        "04cc9b1d08ce38bcaa9d02c488d80d3e6806d17f7eaa7c95982f36a3cbf50b2e")],
                  required=False, test="voice_russian", after=("libraries",), licence="CC BY-NC-SA 4.0", personal=True),
        Component("voice-spare", "Spare voices", "Voice", "Take over if a main voice cannot start", "Piper",
                  hub("rhasspy/piper-voices", "496a42ec36e99a5b544de784a102fbbb35b9967d", [
                      (f"{a}/{b}/{c}/medium/{name}", size, digest, local) for a, b, c, rows in (
                          ("en", "en_GB", "northern_english_male", ((63221984, "41199d55776c142c151e018cf77bea80ca5f01b7b834f81cd781df5b751bf2fb"),
                                                                   (6267, "329d3b90125cef745002616530c245dce72bbdda"), (447, "b8dda261913d66581bdab1b87f7a818016ac940c"))),
                          ("ru", "ru_RU", "dmitri", ((63221984, "9ed9941bac7373f2ec1be36627e0e71a349a59ca5522d4363fd50701db05193a"),
                                                    (6197, "df277a2725f068d0c4fceb79c32b8d682defc891"), (454, "0b4b13b7f1d77d268effeda1ca11056a4d5f8b0e"))))
                      for (size, digest), name, local in zip(rows, (f"{b}-{c}-medium.onnx", f"{b}-{c}-medium.onnx.json", "MODEL_CARD"),
                                                            (f"{b}-{c}-medium.onnx", f"{b}-{c}-medium.onnx.json", f"{b}-{c}-medium.md"))], voices),
                  required=False, licence="CC BY-SA 4.0 and CC0"),
        Component("hearing-english", "Parakeet v3", "Hearing", "Writes down English speech and tells the languages apart", "0.6B int8",
                  hub("istupakov/parakeet-tdt-0.6b-v3-onnx", "14bad591109f9512ad41f964d38c55b3c5d4a67e", [
                      ("config.json", 221, "86a63446577fcf0b79dcba115f2823c36c0e5ceb"),
                      ("decoder_joint-model.int8.onnx", 23543873, "4a4a463225c6fb65618ce2d26b4a38e825a372a170b7dcbc1cd23a3e6d6dc5b0"),
                      ("encoder-model.int8.onnx", 636386400, "9aae7296cc0207f48dab8f983a8a359ec21cf7bdc224d0e70af1a817681cc441"),
                      ("vocab.txt", 93939, "fc43e1c723e262df60b70e1919614417162d1fe2")], HOME / "hearing/english"),
                  after=("libraries",), licence="CC BY 4.0"),
        Component("hearing-russian", "GigaAM v3", "Hearing", "Writes down Russian speech", "e2e CTC int8",
                  hub("istupakov/gigaam-v3-onnx", "7f6d12bba540bd0b3bb1c198ad18d7e5b0f043c2", [
                      ("config.json", 169, "ab2655644ad38746998eb0376fa521c0e6fdcd5e"),
                      ("v3_e2e_ctc.int8.onnx", 224893347, "2e3fcb7a7b66030336fd10c2fcfb033bd1dc7e1bf238fe5cfd83b1d0cfc9d28e"),
                      ("v3_e2e_ctc_vocab.txt", 2007, "57e85ff18d746b7f29249859f94436d079bad0ee")], HOME / "hearing/russian"),
                  test="hearing", after=("libraries", "hearing-english", "voice-english"), licence="MIT"),
        Component("hearing-best", "Qwen3-ASR 1.7B", "Hearing", "Hears better, above all accents, names and speech over music", "Q8_0",
                  hub("ggml-org/Qwen3-ASR-1.7B-GGUF", "3b2c29585c2180452ccb14d3b6b58127f352400d", [
                      ("Qwen3-ASR-1.7B-Q8_0.gguf", 2165035232, "cd5f5ce9d7c9c03ff47d54d7f2726e63a39e61e3001640c5d08b6e4d3aed1e6d"),
                      ("mmproj-Qwen3-ASR-1.7B-Q8_0.gguf", 355709376, "24eaf9a96fa94fe36ed0c1de68d44cccdb3f2229ee614e5b1b5bab951bc37883")], HOME / "hearing/qwen"),
                  required=False, after=("engine", "hearing-russian"), licence="Apache 2.0", needs="3 GB of video memory. Without it the two smaller models go on alone", room=8),
        Component("hearing-accents", "Cohere Transcribe 2.0", "Hearing", "Hears English with an accent far better. Knows no Russian, so it works beside the others", "Q8_0",
                  hub("handy-computer/cohere-transcribe-2.0-gguf", "c5ee570b152bafdede71a08da15a10526d889209", [
                      ("cohere-transcribe-2.0-Q8_0.gguf", 2352361856, "5541edf296d1c2eac72aa299d653ad750dc1161c8986e1a3df560c3f1507d9ca")], HOME / "hearing/cohere")
                  + [File("https://github.com/handy-computer/transcribe.cpp/releases/download/v0.6.0/" + n, size, CACHE / n, digest, keep=False) for n, size, digest in (
                      ("transcribe-native-0.6.0-windows-x86_64-cpu-vulkan.tar.gz", 18044508, "d30604227513b5b6545544940806379b5d4e2349efd47265d4db6611cdab453f"),
                      ("transcribe_cpp-0.6.0-py3-none-any.whl", 53215, "ff3d52a1ae704163a5340ff19c92842b8a9906ca44e1d87e4c5c2178b596d85f"))],
                  marks=(HOME / "hearing/cohere/engine/transcribe.dll", HOME / "hearing/cohere/engine/transcribe_cpp/__init__.py"), step="accents",
                  required=False, after=("libraries", "hearing-russian"), licence="Apache 2.0, engine MIT", needs="3 GB of video memory", space=70_000_000, room=12),
        Component("wake", "Wake word", "Wake word", "Notices his name in any sentence, on this PC only", "Sherpa and openWakeWord",
                  [File("https://github.com/k2-fsa/sherpa-onnx/releases/download/kws-models/sherpa-onnx-kws-zipformer-gigaspeech-3.3M-2024-01-01.tar.bz2",
                        17626723, CACHE / "keywords.tar.bz2", "f170013b4716e41b62b9bfd809687c207cef798ef9bc6534d524e17af9b6561a", keep=False)]
                  + [File("https://github.com/dscripka/openWakeWord/releases/download/v0.5.1/" + n + ".onnx", s, own_wake / (n + ".onnx"), d)
                     for n, s, d in (("embedding_model", 1326578, "70d164290c1d095d1d4ee149bc5e00543250a7316b59f31d056cff7bd3075c1f"),
                                     ("melspectrogram", 1087958, "ba2b0e0f8b7b875369a2c89cb13360ff53bac436f2895cced9f479fa65eb176f"),
                                     ("silero_vad", 1807522, "a35ebf52fd3ce5f1469b2a36158dba761bc47b973ea3382b3186ca15b1f5af28"),
                                     ("hey_jarvis_v0.1", 1271370, "94a13cfe60075b132f6a472e7e462e8123ee70861bc3fb58434a73712ee0d2cb"))],
                  marks=(wake / "keywords.txt", wake / "encoder"), step="wake", test="wake", after=("libraries",),
                  licence="Apache 2.0, wake models CC BY-NC-SA 4.0", personal=True, space=19_000_000),
        Component("pointer", "UI-Venus 1.5 2B", "Vision", "Finds icons and buttons that have no words on them", "Q4_K_M",
                  hub("mradermacher/UI-Venus-1.5-2B-GGUF", "bce3aba5c3c00c260c690092a0cbb60ab8a8df4c", [
                      (POINTER, 1282440864, "2a149b156108ab40d57fd70180588dc9124d63371c4c3b8e89a58b4af693bcb6"),
                      (POINTER_EYES, 445053344, "c266b29e6bcb099390175161d5fc4b83db3950a3bd62c0276ea384e316545aeb")], HOME),
                  required=False, after=("engine",), licence="Apache 2.0", needs="2.4 GB of video memory while in use", room=6),
        Component("meaning", "Words and their meaning", "Memory and music", "Finds files, memories and conversations by meaning, in Rust and without a running model", "potion-multilingual-128M",
                  [File(HF.format("minishlab/potion-multilingual-128M", "73908c3438cf03b6a01bcb9611d62b23d0726f08", n), size, CACHE / ("potion-" + n), sha256=digest, keep=False) for n, size, digest in (
                      ("model.safetensors", 512361560, "14b5eb39cb4ce5666da8ad1f3dc6be4346e9b2d601c073302fa0a31bf7943397"),
                      ("tokenizer.json", 18616131, "19f1909063da3cfe3bd83a782381f040dccea475f4816de11116444a73e1b6a1"))],
                  marks=(HOME / "meaning/words.bin",), step="meaning", test="meaning", licence="MIT", space=145_000_000),
        Component("embeddings", "Multilingual E5", "Memory and music", "Compares meanings, used to match music to a request", "small",
                  hub("intfloat/multilingual-e5-small", "614241f622f53c4eeff9890bdc4f31cfecc418b3", [
                      ("config.json", 655, "60a2a84020f1d74cc53ea9e8c4e91cf4af6c2b68"),
                      ("sentencepiece.bpe.model", 5069051, "cfc8146abe2a0488e9e2a0c56de7952f7c11ab059eca145a0a727afce0db2865"),
                      ("special_tokens_map.json", 167, "e0b1d18ecd0ae4ff1d47bd297d910c0cf83e504b"),
                      ("tokenizer.json", 17082730, "0b44a9d7b51c3c62626640cda0e2c2f70fdacdc25bbbd68038369d14ebdf4c39"),
                      ("tokenizer_config.json", 443, "059214673d9d6d2ee319411e2ffec8c024b816d5"),
                      ("model.safetensors", 470641600, "1a55775f53449dac10a2bcbc312469fac40b96d53198c407081a831f81c98477")], HOME / "text"),
                  test="embeddings", after=("libraries",), licence="MIT"),
    ]
    return {p.id: p for p in parts}


def notes():
    try:
        data = json.loads(NOTES.read_text(encoding="utf8"))
        return data if isinstance(data, dict) else {}
    except (OSError, ValueError):
        return {}


def write(path, value):
    """All or nothing, so a crash cannot leave half a file."""
    with _writing:
        path.parent.mkdir(parents=True, exist_ok=True)
        temp = path.with_name(path.name + ".tmp")
        temp.write_text(json.dumps(value, indent=1, ensure_ascii=False), encoding="utf8")
        temp.replace(path)


def note(part, **facts):
    data = notes()
    data[part.id] = dict(data.get(part.id, {}), version=part.version, at=time.time(), **facts)
    write(NOTES, data)


def mark(key, **facts):
    """Add facts to a part that already has a note."""
    data = notes()
    if key in data:
        data[key].update(facts)
        write(NOTES, data)


def forget(part):
    data = notes()
    if data.pop(part, None):
        write(NOTES, data)


def installed(part, known=None):
    """Looks at the files, not at a promise that they were once written."""
    if part.id == "libraries":
        return libraries_ready()
    if any(not mark.exists() for mark in part.marks):
        return False
    for f in part.files:
        if f.keep and not (f.dest.is_file() and f.dest.stat().st_size == f.size):
            return False
    if part.id == "engine":
        build = (known if known is not None else notes()).get("engine", {}).get("version")
        return not build or build == part.version
    return bool(part.marks or part.files)


def verify(file, cancel=None, progress=None):
    """Reads the whole file. True when it is exactly the one that was tested."""
    if not file.dest.is_file() or file.dest.stat().st_size != file.size:
        return False
    digest = hashlib.sha256() if file.sha256 else hashlib.sha1(f"blob {file.size}\0".encode())
    with file.dest.open("rb") as f:
        while block := f.read(4 << 20):
            if cancel and cancel.is_set():
                raise InterruptedError
            digest.update(block)
            if progress:
                progress(len(block))
    return digest.hexdigest() == (file.sha256 or file.git) if (file.sha256 or file.git) else True
