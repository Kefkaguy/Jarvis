"""Unpacking, setting up and testing each part. do_* finishes a part, test_* returns a problem or None.

Tests run the real thing. Those that need the big libraries run in a second Python, so the launcher itself
stays small and a crash in a model cannot take the window down.
"""
from pathlib import Path
import json
import re
import shutil
import subprocess
import sys
import tarfile
import time
import zipfile
import components
from assets import HOME, PACKAGED, PROGRAM
from downloads import Failure, log

HERE = Path(__file__).resolve().parent
QUIET = dict(creationflags=subprocess.CREATE_NO_WINDOW, stdin=subprocess.DEVNULL)


def python():
    return str(Path(sys.executable).with_name("python.exe"))


def run(args, timeout, **more):
    done = subprocess.run([str(a) for a in args], capture_output=True, text=True, encoding="utf8", errors="replace",
                          timeout=timeout, **QUIET, **more)
    if done.returncode:
        log.error("%s exit %s\n%s", Path(str(args[0])).name, done.returncode, (done.stderr or done.stdout)[-3000:])
    return done


def probe(code, timeout=150):
    """Run a few lines with the app's modules. The last line it prints is the answer."""
    try:
        done = run([python(), "-B", "-X", "utf8", "-c", f"import sys; sys.path.insert(0, {str(HERE)!r})\n{code}"], timeout, cwd=HERE)
    except subprocess.TimeoutExpired:
        return None, "It did not answer in time"
    if done.returncode:
        last = [line for line in done.stderr.strip().splitlines() if line.strip()]
        return None, last[-1][:200] if last else f"It stopped with code {done.returncode}"
    return done.stdout.strip().splitlines()[-1] if done.stdout.strip() else "", None


def swap(fresh, target):
    """Put the new folder in place, and the old one back if that fails."""
    old = target.with_name(target.name + ".old")
    shutil.rmtree(old, ignore_errors=True)
    if target.exists():
        try:
            target.rename(old)
        except OSError:
            raise Failure("Jarvis is still using this part.", "Close Jarvis, then retry.")
    try:
        fresh.rename(target)
    except OSError:
        if old.exists():
            old.rename(target)
        raise
    shutil.rmtree(old, ignore_errors=True)


def unzip(pack, folder, report, keep=lambda name: name):
    with zipfile.ZipFile(pack) as z:
        rows = [(i, keep(i.filename)) for i in z.infolist() if not i.is_dir()]
        rows = [(i, name) for i, name in rows if name]
        for n, (item, name) in enumerate(rows):
            target = (folder / name).resolve()
            if folder.resolve() not in target.parents:
                raise Failure("The archive holds an unexpected path.")
            target.parent.mkdir(parents=True, exist_ok=True)
            with z.open(item) as src, target.open("wb") as dst:
                shutil.copyfileobj(src, dst, 1 << 20)
            if n % 20 == 0:
                report("extracting", n, len(rows))


# --- foundation

def do_libraries(part, report):
    """uv installs the locked list. Progress is the number of packages that are really there."""
    have, need = components.libraries_present()
    if components.libraries_ready():
        return
    uv = next((p for p in (PROGRAM / "uv.exe", HERE.parents[1] / "uv.exe") if p.exists()), None) or shutil.which("uv")
    if not uv:
        raise Failure("The package installer is missing.", "Run the Jarvis setup file again.")
    if not PACKAGED:
        raise Failure(f"{need - have} libraries differ from the tested set.", "This is a developer copy. Run install.ps1 instead.")
    report("configuring", have, need)
    with (HOME / "libraries.log").open("wb") as out:
        proc = subprocess.Popen([str(uv), "--no-config", "--no-progress", "pip", "install", "--python", sys.executable,
                                 "--require-hashes", "--link-mode", "copy", "--compile-bytecode", "-r", str(components.requirements())],
                                stdout=out, stderr=out, **QUIET)
        while proc.poll() is None:
            time.sleep(1.5)
            report("configuring", components.libraries_present()[0], need)
    if proc.returncode:
        tail = (HOME / "libraries.log").read_text(encoding="utf8", errors="replace")[-1500:]
        log.error("libraries\n%s", tail)
        offline = re.search("dns|connect|timed out|network", tail, re.I)
        raise Failure("The libraries could not be downloaded." if offline else "The libraries could not be installed.",
                      "Check the internet connection, then retry." if offline else "The installation log has the details.")


def test_libraries(part):
    have, need = components.libraries_present()
    return None if components.libraries_ready() else f"{need - have} libraries are missing"


def do_engine(part, report):
    fresh = PROGRAM / "llama.part"
    shutil.rmtree(fresh, ignore_errors=True)
    fresh.mkdir(parents=True)
    for f in part.files:
        unzip(f.dest, fresh, report)
    if not (fresh / "llama-server.exe").exists():
        raise Failure("The engine package is incomplete.", "Retry to download it again.")
    report("configuring")
    build, _, kind = part.version.partition(" · ")
    (fresh / "build.txt").write_text(build + ("" if kind == "NVIDIA" else "-" + kind.lower()))
    swap(fresh, PROGRAM / "llama")


def test_engine(part):
    done = run([PROGRAM / "llama/llama-server.exe", "--version"], 40)
    return None if done.returncode == 0 else "The engine does not start on this PC"


def do_player(part, report):
    report("extracting")
    folder = PROGRAM / "musicle"
    folder.mkdir(parents=True, exist_ok=True)
    done = run(["tar", "-xf", part.files[0].dest, "-C", folder, "libmpv-2.dll"], 120)
    if done.returncode:
        raise Failure("The player could not be unpacked.", "If music is playing, close Jarvis and retry.")


def do_radio(part, report):
    folder, temp = PROGRAM / "musicle", components.CACHE / "node"
    shutil.rmtree(temp, ignore_errors=True)
    folder.mkdir(parents=True, exist_ok=True)

    def wanted(name):
        inner = name.partition("/")[2]
        return inner if inner in ("node.exe", "LICENSE") or inner.startswith("node_modules/npm/") else None

    unzip(part.files[0].dest, temp, report, wanted)
    report("configuring")
    shutil.copyfile(temp / "node.exe", folder / "node.exe")
    for name in ("package.json", "package-lock.json"):
        source = next((p for p in (HERE / name, HERE.parents[1] / "packaging/windows" / name) if p.exists()), None)
        if source:
            shutil.copyfile(source, folder / name)
    done = run([folder / "node.exe", temp / "node_modules/npm/bin/npm-cli.js", "ci", "--prefix", folder, "--cache", temp / "cache",
                "--ignore-scripts", "--no-audit", "--no-fund", "--no-update-notifier"], 240)
    shutil.rmtree(temp, ignore_errors=True)
    if done.returncode:
        raise Failure("The music service could not be set up.", "Check the internet connection, then retry.")


def test_radio(part):
    folder = PROGRAM / "musicle"
    done = run([folder / "node.exe", "-e", "require.resolve('youtubei.js',{paths:[process.argv[1]]})", folder], 30)
    return None if done.returncode == 0 else "The music service does not start"


# --- intelligence

def test_language(part):
    """The file header has to be a model this engine can read. Loading it is left to the first launch."""
    import localai
    for f in part.files:
        if "mmproj" in f.dest.name.lower():
            continue
        try:
            about = localai.describe(f.dest)
        except (OSError, ValueError, KeyError) as problem:
            return f"The model file cannot be read ({type(problem).__name__})"
        if not engine_knows(about["kind"]):
            return f"This engine does not support the {about['kind']} architecture yet"
    return None


def engine_knows(kind):
    """llama.cpp stores the names of the architectures it was built with in its library."""
    if not kind:
        return False
    for library in (PROGRAM / "llama/llama.dll", PROGRAM / "llama/libllama.dll"):
        if library.exists():
            return b"\0" + kind.encode() + b"\0" in library.read_bytes()
    return True     # not installed yet, nothing to check against


# --- speech and wake word

SPEAK = """import io, wave, voice
raw = voice.say({text!r})
f = wave.open(io.BytesIO(raw))
print(round(f.getnframes() / f.getframerate(), 2))"""


def spoken(text):
    seconds, problem = probe(SPEAK.format(text=text))
    return problem or (None if float(seconds) > .4 else "The voice stayed silent")


def test_voice_english(part):
    return spoken("Good evening, sir.")


def test_voice_russian(part):
    return spoken("Добрый вечер, сэр.")


def test_hearing(part):
    """He says a sentence and has to understand himself."""
    heard, problem = probe("import voice, hearing\nprint(hearing.hear(voice.say('All systems are ready.'))[0])")
    if problem:
        return problem
    return None if "system" in heard.lower() else f"Speech was not recognised, heard “{heard[:60]}”"


def do_accents(part, report):
    """The engine that runs Cohere: a few libraries and its Python side, both checked before."""
    report("extracting")
    fresh = HOME / "hearing/cohere/engine.part"
    shutil.rmtree(fresh, ignore_errors=True)
    fresh.mkdir(parents=True)
    pack, wheel = (f.dest for f in part.files if not f.keep)
    with tarfile.open(pack, "r:gz") as whole:
        for m in whole.getmembers():
            name = Path(m.name).name
            if m.isfile() and (name.endswith(".dll") or name == "contract.json"):
                (fresh / name).write_bytes(whole.extractfile(m).read())
    with zipfile.ZipFile(wheel) as whole:
        for name in whole.namelist():
            if re.fullmatch(r"transcribe_cpp/\w+\.py", name):
                (fresh / "transcribe_cpp").mkdir(exist_ok=True)
                (fresh / name).write_bytes(whole.read(name))
    if not (fresh / "transcribe.dll").exists() or not (fresh / "transcribe_cpp/__init__.py").exists():
        raise Failure("The listening engine is incomplete.", "Retry to download it again.")
    swap(fresh, HOME / "hearing/cohere/engine")


def do_wake(part, report):
    report("extracting")
    folder = HOME / "wake"
    folder.mkdir(parents=True, exist_ok=True)
    root = "sherpa-onnx-kws-zipformer-gigaspeech-3.3M-2024-01-01/"
    with tarfile.open(part.files[0].dest, "r:bz2") as pack:
        for name in ("encoder", "decoder", "joiner", "tokens.txt", "bpe.model"):
            inside = name if "." in name else name + "-epoch-12-avg-2-chunk-16-left-64.onnx"
            (folder / name).write_bytes(pack.extractfile(root + inside).read())
    report("configuring")
    _, problem = probe("import install_wake\ninstall_wake.install()")
    if problem:
        raise Failure("The wake word could not be prepared.", problem)


def test_wake(part):
    _, problem = probe("import numpy as np\nfrom openwakeword.model import Model\n"
                       "Model(wakeword_models=['hey_jarvis'], inference_framework='onnx').predict(np.zeros(1280, np.int16))")
    return problem


def do_meaning(part, report):
    """The published table is shrunk to a quarter, in a form that is mapped and not loaded."""
    report("building")
    out = part.marks[0]
    out.parent.mkdir(parents=True, exist_ok=True)
    done = run([PROGRAM / "target/release/atlas.exe", "--pack", part.files[0].dest, part.files[1].dest, out], 120)
    if done.returncode:
        raise Failure("The word table could not be built.", "Check that there is space on the disk, then retry.")


def finds_by_meaning():
    """A throwaway index with two sentences. The question shares no word with the right one."""
    import tempfile
    from atlas import EXE, WORDS
    asks = [dict(op="put", source="check", key="a", name="", text="The cat sleeps on the sofa"), dict(op="put", source="check", key="b", name="", text="The bank sent an invoice"),
            dict(op="search", texts=["kitten"], sources=["check"], least=.05)]
    with tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as folder:
        done = subprocess.run([str(EXE), str(Path(folder) / "check.sqlite"), str(WORDS)], input="".join(json.dumps(a) + "\n" for a in asks), capture_output=True, text=True,
                              encoding="utf8", timeout=20, creationflags=subprocess.CREATE_NO_WINDOW)
    lines = done.stdout.strip().splitlines()
    return len(lines) == 3 and [f["key"] for f in json.loads(lines[2]).get("found", [])][:1] == ["a"]


def test_meaning(part):
    return None if finds_by_meaning() else "It does not find things by meaning"


def test_embeddings(part):
    size, problem = probe("import encoder\nprint(encoder.text_vectors(['ready']).shape[1])")
    return problem or (None if size == "384" else "Unexpected answer from the model")


# --- the finished system

def diagnose(tell):
    """The last look before the first launch. Each line is a real check, told as it finishes."""
    rows = [("engine", "Inference engine", lambda: test_engine(None)),
            ("memory", "Memory", lambda: None if memory_answers() else "The memory service does not answer"),
            ("voice", "Voice", lambda: test_voice_english(None)),
            ("hearing", "Hearing", lambda: test_hearing(None)),
            ("wake", "Wake word", lambda: test_wake(None))]
    good = True
    for key, name, check in rows:
        tell(dict(id=key, name=name, state="testing"))
        began = time.monotonic()
        try:
            problem = check()
        except Exception as error:
            log.exception("diagnostics %s", key)
            problem = f"{type(error).__name__}: {error}"
        good = good and not problem
        tell(dict(id=key, name=name, state="failed" if problem else "installed", detail=problem or "",
                  seconds=round(time.monotonic() - began, 1)))
    return good


def memory_answers():
    """A throwaway database, so the check can never touch what he remembers."""
    import tempfile
    with tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as folder:
        done = subprocess.run([str(PROGRAM / "target/release/brain.exe"), str(Path(folder) / "check.sqlite")],
                              input=json.dumps(dict(op="context", learn=False)) + "\n", capture_output=True, text=True,
                              encoding="utf8", timeout=15, creationflags=subprocess.CREATE_NO_WINDOW)
        return '"notes"' in done.stdout
