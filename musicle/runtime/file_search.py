"""Bounded, read-only name search. A result never grants permission to open or change a file."""
from collections import deque
import ctypes as ct
from dataclasses import dataclass
from difflib import SequenceMatcher
from functools import lru_cache
import os
from pathlib import Path
import re
import time


@dataclass
class Matches:
    paths: list[str]
    exact: int
    limited: bool
    skipped: int = 0

    def describe(self):
        if self.exact:
            label = f"Found {self.exact} exact matches"
        elif self.paths:
            label = "No exact match. Closest names"
        else:
            label = "No close names found"
        if self.limited or self.skipped:
            label += " (partial search)"
        return label + ". " + "; ".join(self.paths)

    def reply(self, russian, copied=False):
        if self.exact:
            text = ("Нашёл, сэр. " if russian else "I found it, sir. ") + self.paths[0]
        elif self.paths:
            text = ("Точного совпадения не нашёл. Ближайший вариант — " if russian else
                    "I found no exact match. The closest is ") + self.paths[0]
        else:
            text = "Похожих названий не нашёл, сэр" if russian else "I found no close names, sir"
        if len(self.paths) > 1:
            text += ". Варианты на экране" if russian else ". I've listed the matches"
        if self.limited or self.skipped:
            text += ". Проверил не все папки" if russian else ". I couldn't check every folder"
        if copied:
            text += ". Путь скопирован" if russian else ". Path copied"
        return text + "."


def roots():
    import pc
    drives = ct.windll.kernel32.GetLogicalDrives()
    local = [Path(f"{chr(65+i)}:/") for i in range(26)
             if drives & (1 << i) and ct.windll.kernel32.GetDriveTypeW(f"{chr(65+i)}:\\") in (2, 3)]
    first = [pc.known_folder(key) for key in (*pc.FOLDERS, "home")]
    return [path for path in first if Path(path.anchor) in local and path.is_dir()] + local


def scorer(name):
    query = name.casefold()
    words = re.findall(r"[^\W_]+", query)
    compact = "".join(words)

    @lru_cache(maxsize=4096)
    def score(label, folder):
        if label == query or (not folder and label.rpartition(".")[0] == query):
            return 1.
        stem = label if folder or "." not in label or "." in query else label.rsplit(".", 1)[0]
        if query in label or (words and all(w in label for w in words)):
            return .86 + .1 * min(1., len(query) / len(label))
        # Reject distant lengths and prefixes cheaply before doing an edit comparison.
        if len(compact) < 3 or len(stem) < len(compact) * .55 or len(stem) > len(compact) * 2:
            return 0.
        if compact[0] not in stem[:3] and compact[1:3] not in stem[:4]:
            return 0.
        other = "".join(re.findall(r"[^\W_]+", stem))
        if other == compact:
            return .98
        seq = SequenceMatcher(None, compact, other)
        return min(.94, seq.ratio()) if seq.quick_ratio() >= .6 else 0.

    return score


def search(name, kind="either", active=lambda: True, bases=None, seconds=7):
    """Explore shallow locations first. Never follow junctions, links or network paths."""
    name = name.strip().strip('"').rstrip("\\/").split("\\")[-1].split("/")[-1]
    if not name or name in (".", ".."):
        raise ValueError("Say part of the name.")
    score = scorer(name)
    if re.search("[а-яё]", name, re.I):
        from pc import latin
        native, phonetic = score, scorer(latin(name))

        def score(label, directory):
            return max(native(label, directory), min(.95, phonetic(label, directory)))
    deadline = time.monotonic() + seconds
    candidates = {}
    seen = set()
    skipped = checked = 0
    todo, later = deque(), deque()
    if bases is None:
        bases = roots()
        if kind in ("folder", "location"):
            import apps
            for app in apps.running() + apps.installed():
                path = Path(app["path"])
                if Path(path.anchor) not in bases or not path.exists():
                    continue
                parent = path if path.is_dir() else path.parent
                value = score(app["name"].casefold(), True)
                if value >= .6:
                    candidates[str(parent)] = max(candidates.get(str(parent), 0), value)
                    todo.append(str(parent))
    todo.extend(map(str, bases))
    limited = False
    while todo or later:
        if not active() or time.monotonic() >= deadline or len(seen) >= 100000:
            limited = True
            break
        queue = todo if todo else later
        folder = queue.popleft()
        key = os.path.normcase(folder)
        if key in seen:
            continue
        seen.add(key)
        try:
            with os.scandir(folder) as entries:
                for entry in entries:
                    checked += 1
                    if checked % 128 == 0 and (not active() or time.monotonic() >= deadline):
                        limited = True
                        break
                    label = entry.name.casefold()
                    if label in ("$recycle.bin", "system volume information") or label.startswith("~$"):
                        continue
                    try:
                        if entry.is_symlink():
                            continue
                        directory = entry.is_dir(follow_symlinks=False)
                        if directory:
                            # Name-surrogate reparse points can cross drives or loop. Cloud files need no reads.
                            if getattr(entry.stat(follow_symlinks=False), "st_reparse_tag", 0) & 0x20000000:
                                continue
                            deferred = label in ("windows", "appdata", "node_modules", "site-packages",
                                                 "venv", "__pycache__", "programdata") or label.startswith(".")
                            (later if deferred else queue).append(entry.path)
                    except OSError:
                        skipped += 1
                        continue
                    if (kind == "file" and directory) or (kind == "folder" and not directory):
                        continue
                    if kind == "location" and not directory and label.endswith((".lnk", ".url")):
                        continue
                    value = score(label, directory)
                    if value >= .6:
                        path = folder if kind == "location" and not directory else entry.path
                        candidates[path] = max(candidates.get(path, 0), value)
                        if len(candidates) >= 4000:
                            limited = True
                            break
        except OSError:
            skipped += 1
        if limited:
            break
    exact = sum(value == 1 for value in candidates.values())
    ranked = sorted((p for p in candidates if not exact or candidates[p] == 1),
                    key=lambda p: (-candidates[p], len(p), p.casefold()))
    return Matches(ranked[:12], exact, limited, skipped)
