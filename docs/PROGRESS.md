# Jarvis 2.0 plan and progress

Working branch `jarvis-2`. The first commit is the untouched 0.3.1 app. Status words: done, working, next, not possible here.

## What the audit found

- `51bodila/all-uncensored-ai` is a terminal tool by another author (MIT) that ranks GGUF models and installs one in Ollama. It has no assistant, voice, personality or memory. Jarvis itself lives in this repository. From that project 2.0 takes the weekly ranked model list and the idea of sizing a model to the PC.
- Jarvis 0.3.1: PySide6 window with one Chromium canvas (`orb.py`, `orb.js`), a Python core, a Rust memory engine (`brain.rs`, SQLite), llama.cpp for language and vision, a FastAPI process for speech and music, Node for YouTube Music, mpv for playback.
- Models: Qwen3.5 9B with vision (language), Holo 3.1 0.8B (pointing), GigaAM v3 and Parakeet v3 (hearing), Kokoro British blend and Silero v5.6 (voice), Piper (spare voices), openWakeWord and Sherpa (wake), multilingual E5 (music matching).

## Must not change

- The voice: the Kokoro blend, `assistant_tone`, `english_phonemes`, Silero choices, the F5 option.
- `assistant.py` TASK, GATE, GREET, CHECKIN, OFFER, ANSWER prompts, and the fixed "Done, sir." replies.
- Memory database, music library, chosen model, settings (QSettings `KefCore/Musicle`).
- Owner rules: understand, never special-case phrases. Do it, then say done. Deleting goes to the Recycle Bin.

## Problems worth fixing

| Problem | Plan |
|---|---|
| Setup is an Inno page that shows "step 5 of 9" for minutes, no speed, no pause | Own launcher with a download manager that reports real bytes |
| Default model is fixed in code | Recommendation engine over a live list, checked against the engine and the PC |
| No way to add, remove, measure or repair a model in the app | Model manager |
| Typed chat gives one spoken line, no long answers, history or files | Conversation workspace with streaming |
| Long replies are synthesised whole before the first word | Speak sentence by sentence, same voice |
| Settings and small inputs are old Qt dialogs | In-app pages |
| No view of what is running | System monitor with measured values |

## Progress

| Phase | State |
|---|---|
| Discovery | done, above |
| Architecture, registry, bridge | done, `docs/ARCHITECTURE.md` |
| Design system, core, components | done, `ui/src` |
| Launcher: detection, recommendation, downloads, verification, diagnostics | done |
| Application: command, conversations, memory, music, models, system, settings | done |
| Integration with voice, memory, tools, permissions | done |
| Speed | done, `docs/TESTING.md` |
| Packaging | done, `dist/Jarvis-Setup.exe`, unsigned |
| Visual refinement from screenshots | done, three rounds |

## 3.0

| Wish | State |
|---|---|
| Command page is a conversation too, remembers the last questions, saved | done |
| Search like the large assistants, answer directly with sources | done |
| Know the music in the library, play from it first | done, taste from a Spotify or YouTube sign-in is not allowed by their rules, exports and playlist links are used |
| See the window instead of guessing from open programs, note it every few hours, look up unknown programs | done |
| No guessing about pictures | done |

## Decisions

- PySide6 stays, see the architecture document.
- Deleting stays without a question by default, because it goes to the Recycle Bin and the owner asked for that. Permissions can be set to Ask or Never per kind of action.
- The standard language model stays at the version all prompts were tested with. Added models can be updated.
- Reading the uncensored list is optional and never the recommendation.

## 4.0

Done: cards and A2UI tools, 3D models, resting models, live view, tasks with several parts, clearing the calendar and the music, UI-Venus for pointing. Open: better drawings, Cohere's engine (an optional part under Models, installed by the owner), a real Gmail account.

## Open

- A release server. Updates come from a file, or from an address the owner enters.
- A code signature. Windows warns about the unsigned setup file.
- Echo cancellation. Jarvis ignores his own name while he speaks, but with loud speakers a headset is better.
- Not possible here: AMD and Intel cards, Windows 10, high-density displays on real hardware, the F5 voice (gated files).
