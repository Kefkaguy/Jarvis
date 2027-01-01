"""Runs a few fixed questions to Windows. The text of a script is always written here, what changes is handed over beside it and never becomes part of it."""
import os
import subprocess


def ps(script, seconds=25, **values):
    """The answer of Windows PowerShell as text, empty when there is none."""
    try:
        done = subprocess.run(["powershell", "-NoProfile", "-NonInteractive", "-Command", "[Console]::OutputEncoding=[Text.Encoding]::UTF8;" + script], capture_output=True, timeout=seconds,
                              creationflags=subprocess.CREATE_NO_WINDOW, env={**os.environ, **values})
    except (OSError, subprocess.TimeoutExpired):
        return ""
    return done.stdout.decode("utf8", "replace") if not done.returncode else ""


def run(words, seconds=25):
    """(whether it worked, what it said) of one program of Windows."""
    try:
        done = subprocess.run(words, capture_output=True, timeout=seconds, creationflags=subprocess.CREATE_NO_WINDOW)
    except (OSError, subprocess.TimeoutExpired):
        return False, ""
    raw = done.stdout
    for code in ("utf8", "oem"):
        try:
            return not done.returncode, raw.decode(code)
        except UnicodeDecodeError:
            continue
    return not done.returncode, raw.decode("utf8", "replace")
