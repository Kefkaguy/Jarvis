"""What this PC is made of, measured. Nothing here is guessed: a value Windows does not report is None.

The registry route for graphics memory follows all-uncensored-ai (MIT, 51bodila).
"""
from pathlib import Path
import ctypes as ct
import os
import platform
import shutil
import subprocess
import sys

GIB = 2 ** 30
ADAPTERS = r"SYSTEM\CurrentControlSet\Control\Class\{4d36e968-e325-11ce-bfc1-08002be10318}"


class Memory(ct.Structure):
    _fields_ = [("size", ct.c_ulong), ("load", ct.c_ulong)] + [
        (n, ct.c_ulonglong) for n in ("total", "free", "a", "b", "c", "d", "e")]


class NvMemory(ct.Structure):
    _fields_ = [(n, ct.c_ulonglong) for n in ("total", "free", "used")]


class NvUse(ct.Structure):
    _fields_ = [("gpu", ct.c_uint), ("memory", ct.c_uint)]


class Nvml:
    """The driver's own library. Asking it costs microseconds, starting nvidia-smi costs a tenth of a second."""

    def __init__(self):
        self.lib, self.cards = None, []
        for name in ("nvml.dll", r"C:\Program Files\NVIDIA Corporation\NVSMI\nvml.dll"):
            try:
                self.lib = ct.CDLL(name)
                break
            except OSError:
                continue
        if not self.lib or self.lib.nvmlInit_v2():
            self.lib = None
            return
        count = ct.c_uint()
        self.lib.nvmlDeviceGetCount_v2(ct.byref(count))
        for i in range(count.value):
            card = ct.c_void_p()
            if not self.lib.nvmlDeviceGetHandleByIndex_v2(i, ct.byref(card)):
                self.cards.append(card)

    def text(self, call, *args):
        buffer = ct.create_string_buffer(96)
        return None if call(*args, buffer, 96) else buffer.value.decode(errors="replace")

    def number(self, call, card, *args):
        value = ct.c_uint()
        return None if call(card, *args, ct.byref(value)) else value.value

    def read(self):
        rows = []
        for card in self.cards:
            memory, use = NvMemory(), NvUse()
            if self.lib.nvmlDeviceGetMemoryInfo(card, ct.byref(memory)):
                continue
            busy = None if self.lib.nvmlDeviceGetUtilizationRates(card, ct.byref(use)) else use.gpu
            power = self.number(self.lib.nvmlDeviceGetPowerUsage, card)
            rows.append(dict(vendor="nvidia", name=self.text(self.lib.nvmlDeviceGetName, card) or "NVIDIA graphics",
                             vram=memory.total, free=memory.free, used=memory.used, busy=busy,
                             heat=self.number(self.lib.nvmlDeviceGetTemperature, card, 0),
                             watts=None if power is None else round(power / 1000)))
        return rows

    def driver(self):
        return self.text(self.lib.nvmlSystemGetDriverVersion) if self.lib else None


_nvml = None


def nvml():
    global _nvml
    if _nvml is None:
        _nvml = Nvml()
    return _nvml


def memory():
    status = Memory(ct.sizeof(Memory))
    ct.windll.kernel32.GlobalMemoryStatusEx(ct.byref(status))
    return dict(total=status.total, free=status.free)


def registry(path, *names):
    import winreg
    out = {}
    try:
        with winreg.OpenKey(winreg.HKEY_LOCAL_MACHINE, path) as key:
            for name in names:
                try:
                    out[name] = winreg.QueryValueEx(key, name)[0]
                except OSError:
                    pass
    except OSError:
        pass
    return out


def vendor(name):
    low = name.lower()
    return next((v for v, words in dict(nvidia=("nvidia", "geforce", "quadro"), amd=("amd", "radeon"),
                                        intel=("intel", "arc")).items() if any(w in low for w in words)), "other")


def adapters():
    """Cards other than NVIDIA, from the registry. Its 64-bit size is right, the old 32-bit one stops at 4 GB."""
    rows = []
    for i in range(16):
        found = registry(f"{ADAPTERS}\\{i:04d}", "DriverDesc", "HardwareInformation.qwMemorySize", "DriverVersion")
        size = found.get("HardwareInformation.qwMemorySize")
        if isinstance(size, bytes):
            size = int.from_bytes(size, "little")
        name = str(found.get("DriverDesc", "")).strip()
        if name and size and vendor(name) in ("amd", "intel"):
            rows.append(dict(vendor=vendor(name), name=name, vram=size, free=None, used=None, busy=None,
                             heat=None, watts=None, driver=found.get("DriverVersion")))
    return rows


def graphics():
    cards = nvml().read() + adapters()
    return sorted(cards, key=lambda c: -c["vram"])


def processor():
    found = registry(r"HARDWARE\DESCRIPTION\System\CentralProcessor\0", "ProcessorNameString", "~MHz")
    try:
        import psutil
        cores = psutil.cpu_count(logical=False)
    except ImportError:
        cores = None
    feature = ct.windll.kernel32.IsProcessorFeaturePresent
    return dict(name=" ".join(str(found.get("ProcessorNameString") or platform.processor()).split()),
                cores=cores, threads=os.cpu_count(), arch=platform.machine(),
                avx2=bool(feature(40)), avx512=bool(feature(41)))


def windows():
    build = sys.getwindowsversion().build
    edition = registry(r"SOFTWARE\Microsoft\Windows NT\CurrentVersion", "DisplayVersion").get("DisplayVersion", "")
    return dict(name=f"Windows {11 if build >= 22000 else 10}", build=build, edition=edition)


def disk(path):
    """Space on the volume that will hold path, which need not exist yet."""
    spot = Path(path)
    while not spot.exists() and spot != spot.parent:
        spot = spot.parent
    use = shutil.disk_usage(spot)
    return dict(drive=str(spot.anchor), total=use.total, free=use.free)


def backends(cards):
    """Ways the engine can compute here. CUDA needs the driver, Vulkan its loader."""
    system = Path(os.environ["SystemRoot"]) / "System32"
    kinds = {c["vendor"] for c in cards}
    return [dict(id="cuda", name="CUDA", on="nvidia" in kinds),
            dict(id="vulkan", name="Vulkan", on=bool(cards) and (system / "vulkan-1.dll").exists()),
            dict(id="cpu", name="Processor", on=True)]


def runtimes():
    """AI programs that are installed already. Their models can be used without downloading them again."""
    local = Path(os.environ["LOCALAPPDATA"])
    known = {"Ollama": local / "Programs/Ollama/ollama.exe", "LM Studio": local / "Programs/LM Studio/LM Studio.exe",
             "Jan": local / "Programs/Jan/Jan.exe"}
    found = [name for name, path in known.items() if path.exists()]
    if "Ollama" not in found and shutil.which("ollama"):
        found.append("Ollama")
    if shutil.which("llama-server"):
        found.append("llama.cpp")
    return found


def microphone():
    """Names of the sound inputs, straight from Windows. Needs no Python audio library."""
    winmm = ct.windll.winmm

    class Caps(ct.Structure):
        _fields_ = [("mid", ct.c_ushort), ("pid", ct.c_ushort), ("version", ct.c_uint), ("name", ct.c_wchar * 32),
                    ("formats", ct.c_uint), ("channels", ct.c_ushort), ("reserved", ct.c_ushort)]
    names = []
    for i in range(winmm.waveInGetNumDevs()):
        caps = Caps()
        if not winmm.waveInGetDevCapsW(ct.c_size_t(i), ct.byref(caps), ct.sizeof(caps)):
            names.append(caps.name)
    return names


def checks(found):
    """What must hold for Jarvis to run here, each with the measured reason."""
    ram, space = found["memory"]["total"] / GIB, found["disk"]["free"] / GIB
    card = found["graphics"][0] if found["graphics"] else None
    size = card["vram"] / GIB if card else 0
    rows = [
        ("windows", "Windows", "ok" if found["windows"]["build"] >= 19041 else "fail",
         f"{found['windows']['name']} build {found['windows']['build']}"),
        ("cpu", "Processor", "ok" if found["cpu"]["avx2"] else "fail",
         "AVX2 available" if found["cpu"]["avx2"] else "The speech models need a processor with AVX2"),
        ("memory", "Memory", "ok" if ram >= 15 else "warn" if ram >= 7.5 else "fail", f"{ram:.0f} GB installed"),
        ("graphics", "Graphics", "ok" if size >= 7.5 else "warn",
         f"{size:.0f} GB of video memory" if card else "No graphics card with its own memory, the processor will think"),
        ("disk", "Storage", "ok" if space >= 25 else "warn" if space >= 14 else "fail",
         f"{space:.0f} GB free on {found['disk']['drive']}"),
        ("microphone", "Microphone", "ok" if found["microphones"] else "warn",
         found["microphones"][0] if found["microphones"] else "None connected, typing still works"),
    ]
    return [dict(id=i, name=n, state=s, detail=d) for i, n, s, d in rows]


def detect(folder=None):
    folder = folder or Path(os.environ["LOCALAPPDATA"])
    cards = graphics()
    found = dict(windows=windows(), cpu=processor(), memory=memory(), graphics=cards, driver=nvml().driver(),
                 disk=disk(folder), backends=backends(cards), runtimes=runtimes(), microphones=microphone())
    found["checks"] = checks(found)
    found["engine"] = ("cuda" if any(c["vendor"] == "nvidia" and c["vram"] > 3.5 * GIB for c in cards)
                       else "vulkan" if any(c["vram"] > 3.5 * GIB for c in cards) and found["backends"][1]["on"] else "cpu")
    return found


if __name__ == "__main__":
    import json
    print(json.dumps(detect(), indent=1, ensure_ascii=False, default=str))
