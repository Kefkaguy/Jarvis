# Architecture of Jarvis 2.0

```
 launcher.py ─┐                                   ┌─ api.py (FastAPI, port 8778): hearing, voice, music discovery
              ├─ view.py ── ui/*.js (one page)     ├─ llama-server (18781): language and vision
 desktop.py ──┘     │                              ├─ llama-server (18782): pointing, loads on first use
                 rpc.py: call / event              ├─ brain.exe (Rust, stdin and stdout): memory in SQLite
                                                   └─ node radio.mjs: YouTube Music
```

| Part | File | What it owns |
|---|---|---|
| Application shell | `desktop.py`, `shell.py`, `view.py` | Window, tray, one copy, audio out, player, turn taking |
| Launcher and installer | `launcher.py`, `models_admin.py`, `setup_steps.py` | First setup, repair, updates. Needs only PySide6, requests and psutil |
| Model registry | `components.py` | Manifest of every part: source, size, checksum, licence, what it depends on |
| Recommendation | `recommend.py`, `hardware.py` | Fit, quality, speed, reasons |
| Downloads | `downloads.py` | Queue, pause, resume, retry, verification, recovery |
| Inference | `conversation.py`, `localai.py` | One llama.cpp server, layer placement, switching with a way back |
| Orchestration | `assistant.py`, `agent.py`, `chats.py` | Spoken plan, tasks on the PC, written conversations |
| Voice | `voice.py`, `russian.py`, `hearing.py`, `listener.py`, `sound.py` | Speaking, hearing, wake word, sentence pieces, frequency bands |
| Memory | `src/bin/brain.rs`, `orb.py` | Notes, reminders, activity, taste, rows for the page |
| Tools and permission | `agent.py`, `pc.py`, `screen.py`, `web.py`, `permissions.py` | Every tool asks `permissions.py` first |
| Monitoring | `monitor.py`, `speeds.py` | Measured values only |
| Updates | `updates.py` | Version, backups, restore, checked setup files |
| Interface | `ui/src` (TypeScript, Preact) | Bundled to `musicle/runtime/ui` by `ui/build.ps1` |

## Why this stack

PySide6 stays because playback, global hotkey, tray, native video and the microphone are already built on it. Tauri or Electron would have added a second runtime without removing Python. The page is written in TypeScript with Preact (4 KB) and has no HTML file: `view.py` puts the bundle into a blank page that can neither navigate, read files nor reach the network.

## The bridge

- `bridge.call(id, "service.method", params)` always gets exactly one `answer` event: `{id, ok, result}` or `{id, ok: false, problem: {code, message, hint}}`.
- Slow methods run on a pool of six workers. Methods marked `window=True` touch Qt and run on the window's thread.
- Events: `state` (20 times a second, only when something changed), `chat`, `install`, `system`, `diagnose`, `repair`, `library`, `catalog`, `paths`, `setup`, `say`.
- Only methods marked with `@method` can be called.

## Who answers

1. Speech, the command line and deeds from a conversation go to `assistant.Brain.decide`. One constrained model call picks an action and writes the reply.
2. Simple deeds (`press`, `open`, `watch`, `look_up`, `weather`) run at once, anything else step by step in `agent.py`.
3. A written message first gets a yes or no: is this a deed or a question. Questions are streamed by `chats.py` in their own slot, so the spoken path keeps its warm start. Speaking to Jarvis stops a running written answer.

## Intelligence core

`ui/src/core.ts`: 284 closed strands on a torus, 36,000 vertices in one WebGL draw call, 2,100 flowing grains. A pose (opening, twist, tilt, gather, tear and so on) belongs to each state and the core eases between them. While he listens or speaks, twelve frequency bands of the real sound bend the strands. Light mode uses 104 strands at half the frame rate. It stops when the window is hidden.
