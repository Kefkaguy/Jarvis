"""Finding, adding, measuring, updating and removing parts and language models."""
from pathlib import Path
import json
import shutil
import threading
import time
import requests
import components
import hardware
import localai
import recommend
import setup_steps
from assets import HOME, PROGRAM
from downloads import LOG, Manager
from speeds import speeds
from rpc import Problem, method

CHOICE = HOME / "install.json"      # profile and options of this installation


class Models:
    def __init__(self, emit):
        self.emit = emit
        self.hardware = None
        self.manager = Manager(emit, self.options()["parallel"], setup_steps)
        self.extra = {}
        self.busy = threading.Lock()

    def close(self):
        self.manager.close()

    def options(self):
        data = recommend.load(CHOICE)
        return dict(dict(profile="", parallel=2, engine="", chosen=None, finished=False), **data)

    @method
    def choose(self, **changes):
        allowed = {k: v for k, v in changes.items() if k in ("profile", "parallel", "engine", "chosen", "finished")}
        components.write(CHOICE, dict(self.options(), **allowed))
        if "parallel" in allowed:
            self.manager.limit(allowed["parallel"])
        return self.options()

    @method
    def detect(self):
        self.hardware = hardware.detect(HOME)
        return self.hardware

    def engine(self):
        """What is installed stays, a fresh install follows the hardware."""
        chosen = self.options()["engine"]
        if chosen in components.ENGINES:
            return chosen
        built = PROGRAM / "llama/build.txt"
        if built.exists():
            text = built.read_text(errors="replace")
            return "cpu" if text.endswith(("-cpu", "-processor")) else "vulkan" if text.endswith("-vulkan") else "cuda"
        return (self.hardware or self.detect())["engine"]

    def parts(self):
        """Built-in parts plus models the owner added."""
        parts = components.catalogue(self.engine())
        for key, about in components.notes().items():
            if key.startswith("model:") and about.get("part") and key not in parts:
                p = about["part"]
                parts[key] = components.Component(key, p["name"], "Added models", p["purpose"], p["version"], [
                    components.File(f["url"], f["size"], Path(f["dest"]), f["sha256"]) for f in p["files"]], required=False,
                    test="language", after=("engine",), licence=p["licence"], model=p["model"])
        return dict(parts, **self.extra)

    @method
    def overview(self):
        """Every part with its state. Running jobs win over what is on disk."""
        known, rows = components.notes(), []
        jobs = {j["id"]: j for j in self.manager.snapshot()["jobs"]}
        primary = localai.current()["path"]
        card = max([c["vram"] for c in self.hardware["graphics"]], default=0) if self.hardware else None
        for p in self.parts().values():
            there = components.installed(p, known)
            job = jobs.get(p.id)
            rows.append(dict(id=p.id, name=p.name, category=p.category, purpose=p.purpose, version=p.version, size=p.size, space=p.space,
                             required=p.required, fits=card is None or card >= p.room * .93e9, licence=p.licence, needs=p.needs, personal=p.personal, installed=there,
                             fresh=known.get(p.id, {}).get("fresh"), state=job["state"] if job and job["state"] != "installed" else "installed" if there else "pending",
                             place=str(p.files[0].dest.parent) if p.files and p.files[0].keep else str(p.marks[0].parent) if p.marks else "",
                             active=any(str(f.dest) == primary for f in p.files), removable=not p.required or p.id == "primary"))
        return dict(parts=rows, categories=components.CATEGORIES, unfinished=self.manager.unfinished(), options=self.options(),
                    install=self.manager.snapshot(), complete=all(r["installed"] for r in rows if r["required"] and r["id"] != "primary") and self.has_model())

    def has_model(self):
        return Path(localai.current()["path"]).is_file()

    @method
    def advise(self, profile="balanced", refresh=False):
        if profile not in recommend.PROFILES:
            raise Problem("Unknown profile")
        result = recommend.recommend(profile, self.hardware or self.detect(), refresh)
        result["profiles"] = {k: dict(name=p["name"], about=p["about"]) for k, p in recommend.PROFILES.items()}
        return result

    @method
    def discover(self, query="", kind="original", refresh=False):
        """The ranked list, or exactly the page someone pasted."""
        found = self.hardware or self.detect()
        ranked = recommend.rank("balanced", found, "all" if query else kind, refresh, deep=12)
        words = query.lower().split()
        rows = [r for r in ranked["rows"] if all(w in (r["name"] + " " + (r["maker"] or "") + " " + r["repo"]).lower() for w in words)]
        have = {p.model.get("repo") for p in self.parts().values() if p.model and components.installed(p)}
        for r in rows:
            r["installed"] = r["repo"] in have
        return dict(rows=rows[:40], total=len(rows), source=ranked["source"], at=ranked["at"], room=ranked["room"])

    @method
    def files(self, repo):
        """Which sizes a model comes in and whether each fits here."""
        repo = repo.strip().removeprefix("https://huggingface.co/").removeprefix("hf.co/").strip("/")
        repo = "/".join(repo.split("/")[:2])
        if repo.count("/") != 1:
            raise Problem("Paste a model page such as unsloth/Qwen3.5-9B-GGUF.")
        try:
            found, facts = recommend.choices(repo), recommend.look_up(repo)
        except requests.HTTPError as problem:
            raise Problem("There is no such model page, or it is closed." if problem.response.status_code in (401, 403, 404) else "Hugging Face did not answer.")
        room = recommend.room_here(self.hardware or self.detect())
        eyes = found["eyes"][0][1] if found["eyes"] else 0
        rows = []
        for quant, files in found["quants"].items():
            size = sum(s for _, s, _ in files)
            state, need, _ = recommend.fit(size, eyes, room)
            rows.append(dict(quant=quant, size=size, fit=state, need=round(need)))
        rows.sort(key=lambda r: r["size"])
        return dict(repo=repo, rows=rows, vision=bool(eyes), facts=dict(facts, supported=setup_steps.engine_knows(facts["kind"])))

    @method
    def add(self, repo, quant=None, name=None):
        part = recommend.component(repo, quant, name)
        self.register(part)
        self.manager.install([part])
        return part.id

    def register(self, part):
        self.extra[part.id] = part
        components.note(part, part=dict(name=part.name, purpose=part.purpose, version=part.version, licence=part.licence, model=part.model, files=[
            dict(url=f.url, size=f.size, dest=str(f.dest), sha256=f.sha256) for f in part.files]))

    @method
    def plan(self, profile="balanced", quant=None, repo=None, skip=()):
        """What an installation with these choices would download."""
        parts = {k: p for k, p in components.catalogue(self.engine()).items() if p.required or k not in skip}
        advice = None
        if repo:
            advice = dict(repo=repo, quant=quant)
        elif profile in recommend.PROFILES:
            pick = self.advise(profile)["pick"]
            advice = pick and dict(repo=pick["repo"], quant=pick["quant"])
        standard = parts["primary"].model
        if advice and (advice["repo"], advice["quant"]) != (standard["repo"], standard["quant"]):
            own = recommend.component(advice["repo"], advice["quant"])
            own.required = True
            del parts["primary"]
            parts[own.id] = own
        known = components.notes()
        missing = [p for p in parts.values() if not components.installed(p, known)]
        self.planned = parts
        return dict(parts=[p.id for p in parts.values()], missing=[p.id for p in missing], download=sum(p.size - self.manager.present(p) for p in missing),
                    space=sum(p.size * all(f.keep for f in p.files) + p.space for p in missing), disk=hardware.disk(HOME),
                    model=advice)

    @method
    def install(self, parts):
        """Begin, or carry on with, the given parts."""
        every = dict(self.parts(), **getattr(self, "planned", {}))
        wanted = [every[i] for i in parts if i in every]
        known = components.notes()
        for p in wanted:
            if p.id.startswith("model:"):
                self.register(p)
        need = [p for p in wanted if not components.installed(p, known)]
        # Whatever these build on comes along.
        for p in list(need):
            need += [every[i] for i in p.after if i in every and every[i] not in need and not components.installed(every[i], known)]
        if need:
            self.manager.install(need)
        return [p.id for p in need]

    @method
    def pause(self, part=None):
        self.manager.pause(part)
        return True

    @method
    def resume(self, part=None):
        self.manager.resume(part)
        return True

    @method
    def cancel(self, part):
        self.manager.cancel(part)
        if part.startswith("model:") and not components.installed(self.parts().get(part) or components.Component(part, "", "", "", "")):
            self.extra.pop(part, None)
            components.forget(part)
        return True

    @method
    def repair(self, part=None):
        """Reads every file in full and replaces only what is missing or damaged."""
        parts = [p for p in self.parts().values() if (p.id == part if part else components.installed(p) or p.required and p.id != "primary")]
        whole = sum(p.size for p in parts if all(f.keep for f in p.files)) or 1
        done, broken = 0, []

        def step(n):
            nonlocal done
            done += n
            now = time.monotonic()
            if now - step.last > .2:
                step.last = now
                self.emit("repair", dict(progress=min(1, done / whole), name=p.name))
        step.last = 0
        for p in parts:
            bad = [f for f in p.files if f.keep and not components.verify(f, progress=step)]
            if bad or not components.installed(p):
                for f in bad:
                    Manager.discard(f.dest)
                broken.append(p)
        self.emit("repair", dict(progress=1, name=""))
        if part and not broken and parts and parts[0].step and part != "libraries":
            broken = parts      # asked for by name: unpack it afresh as well
            for mark in parts[0].marks[:1]:
                if part != "engine":
                    Manager.discard(mark)
        if broken:
            self.manager.install(broken)
        return dict(checked=len(parts), broken=[p.id for p in broken])

    @method
    def remove(self, part):
        """Only added and optional parts. The model in use is protected."""
        p = self.parts().get(part)
        if not p:
            raise Problem("That part is already gone.")
        if p.required and p.id != "primary":
            raise Problem(f"Jarvis cannot run without {p.name}.")
        current = localai.current()["path"]
        if any(str(f.dest) == current for f in p.files):
            raise Problem("This model is in use.", "Switch to another one first.")
        if p.id == "primary" and len(self.usable()) < 2:
            raise Problem("This is the only model Jarvis has.", "Add another one first.")
        size = 0
        for f in p.files:
            if f.dest.is_file():
                size += f.dest.stat().st_size
                try:
                    f.dest.unlink()
                except PermissionError:
                    raise Problem(f"{p.name} is in use right now.", "Wait a moment and try again.")
        if p.id.startswith("model:"):
            try:
                p.files[0].dest.parent.rmdir()
            except OSError:
                pass
        self.extra.pop(part, None)
        components.forget(part)
        localai.scan(refresh=True)
        return dict(freed=size)

    def usable(self):
        return [r for r in localai.scan(refresh=True) if r["fits"]]

    @method
    def local(self, refresh=False):
        """Every language model on this PC, also those that came with other programs."""
        measured, now = recommend.load(recommend.SPEEDS), localai.current()
        on = localai.enabled()
        rows = [dict(r, active=on and r["path"] == now["path"], speed=measured.get(r["path"])) for r in localai.scan(refresh)]
        return dict(rows=rows, enabled=on, current=dict(name=now["name"], path=now["path"], size=now["size"], there=Path(now["path"]).is_file()),
                    servers=[dict(name=n, port=p, models=m) for n, p, m in localai.servers()])

    @method
    def measure(self):
        """A short standard task on the model in use. The engine's own clock does the timing."""
        import conversation
        if not localai.enabled():
            raise Problem("Switch a model on first.")
        if not self.busy.acquire(blocking=False):
            raise Problem("A measurement is already running.")
        try:
            chosen = localai.current()
            with conversation.session():
                headers = conversation.boot()
                note = conversation.placement()
                text = "Explain in plain words how a heat pump warms a house in winter. " * 24
                r = conversation.local.post(conversation.URL + "/v1/chat/completions", headers=headers, timeout=90, json=dict(
                    model="front", messages=[dict(role="user", content=text)], max_tokens=160, temperature=0, id_slot=2, cache_prompt=False))
                r.raise_for_status()
            timings = r.json()["timings"]
            speeds.heard(timings)
            whole = note.get("layers", 0) > chosen["layers"]
            recommend.remember_speed(chosen["path"], timings["predicted_per_second"], chosen["size"], on_card=whole and not chosen["experts"],
                                     prompt=timings.get("prompt_per_second"))
            return dict(rate=round(timings["predicted_per_second"], 1), prompt=round(timings.get("prompt_per_second") or 0),
                        layers=note.get("layers"), all=chosen["layers"] + 1, whole=whole)
        finally:
            self.busy.release()

    @method
    def updates(self):
        """Compares the checksums of added models with what their pages offer today."""
        fresh = []
        for p in self.parts().values():
            if not p.model or not components.installed(p):
                continue
            try:
                page = recommend.choices(p.model["repo"])
            except (requests.RequestException, KeyError, ValueError):
                continue
            offered = {digest for _, _, digest in page["quants"].get(p.model["quant"], [])}
            have = {f.sha256 for f in p.files if "mmproj" not in f.dest.name.lower()}
            new = bool(offered) and not have <= offered
            if p.id != "primary":       # the standard model stays at the version everything was tested with
                components.mark(p.id, fresh=new)
                if new:
                    fresh.append(p.id)
        return dict(fresh=fresh)

    @method
    def update(self, part):
        """The new files come first, the old ones go only when they are complete."""
        p = self.parts().get(part)
        if not p or not p.model or part == "primary":
            raise Problem("There is no update for this part.")
        fresh = recommend.component(p.model["repo"], p.model["quant"], p.name)
        for f in fresh.files:
            old = next((o for o in p.files if o.dest == f.dest), None)
            if old and old.sha256 != f.sha256 and f.dest.exists():
                if str(f.dest) == localai.current()["path"]:
                    raise Problem("This model is in use.", "Switch to another one, then update it.")
                f.dest.unlink()
        self.register(fresh)
        self.manager.install([fresh])
        return True

    @method
    def store(self, folder=""):
        """Where added models are kept from now on. Existing ones stay where they are."""
        if folder:
            place = Path(folder)
            if not place.is_dir():
                raise Problem("That folder does not exist.")
            try:
                probe = place / ".jarvis"
                probe.touch()
                probe.unlink()
            except OSError:
                raise Problem("Jarvis may not write to that folder.")
            components.write(HOME / "storage.json", dict(models=str(place)))
            localai.add_folder(place)
        return dict(folder=str(recommend.folder()), disk=hardware.disk(recommend.folder()))

    @method
    def log(self):
        try:
            return LOG.read_text(encoding="utf8", errors="replace")[-20000:]
        except OSError:
            return ""

    @method
    def diagnose(self):
        return setup_steps.diagnose(lambda row: self.emit("diagnose", row))

    @method
    def tidy(self):
        """Leftovers of finished or abandoned downloads."""
        if self.manager.busy():
            raise Problem("Something is still being installed.")
        freed = 0
        for path in [*components.CACHE.rglob("*"), *HOME.glob("*.part"), *recommend.folder().glob("*/*.part")] if HOME.exists() else []:
            if path.is_file():
                freed += path.stat().st_size
                Manager.discard(path)
        shutil.rmtree(components.CACHE, ignore_errors=True)
        return dict(freed=freed)


def ready():
    """Enough on disk to open Jarvis at once?"""
    known = components.notes()
    engine = "cuda" if not (PROGRAM / "llama/build.txt").exists() or "-" not in (PROGRAM / "llama/build.txt").read_text() else "cpu"
    return all(components.installed(p, known) for p in components.catalogue(engine).values() if p.required and p.id not in ("primary", "libraries")) \
        and components.libraries_ready()


if __name__ == "__main__":
    admin = Models(lambda kind, data: None)
    view = admin.overview()
    print(json.dumps({r["id"]: r["state"] for r in view["parts"]}), view["complete"], ready())
    for profile in recommend.PROFILES:
        plan = admin.plan(profile)
        print(profile, plan["model"], plan["missing"], f"{plan['download'] / 1e9:.1f} GB")
