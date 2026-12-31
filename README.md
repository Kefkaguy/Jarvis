# Jarvis

A personal intelligence that lives on your own Windows PC. Say “Jarvis” in any sentence, in English or Russian, or write to him. He answers, plays music, opens programs, presses buttons, finds files, looks things up and remembers what you tell him. Language, vision, hearing and voice all run locally.

![Command centre](docs/images/command.png)

## Start

Run `Jarvis-Setup.exe`. The launcher looks at your PC, recommends a model, downloads and tests everything, and opens Jarvis. Details in [docs/INSTALL.md](docs/INSTALL.md).

## What is where

| Page | For |
|---|---|
| Command | Talking, typing orders, what is going on now |
| Conversations | Long written answers, code, files, pictures, history, search, export |
| Memory | Notes, reminders, activity, apps, music taste. View, change, erase, export |
| Music | Library, playlists, player, radio |
| Models | What he thinks with, measuring, discovering, adding, removing, repairing |
| System | Graphics card, processor, memory, services, storage, measured live |
| Settings | Voice, listening, personality, appearance, performance, privacy, permissions, updates |

Ctrl K searches everything. Ctrl 1 to 7 change pages. Escape returns to Command.

## What he will not do

He asks before spending money, never types passwords or card numbers, does not solve human checks, and puts deleted files into the Recycle Bin. Under Settings, Permissions, every kind of action can be allowed, asked about or forbidden.

## The internet is used for

Music and videos, searches, pages and weather you ask for, and downloads. Speech, conversations, files and pictures are not sent anywhere.

## Developers

- [Architecture](docs/ARCHITECTURE.md), [models and recommendation](docs/MODELS.md), [test results](docs/TESTING.md), [plan and progress](docs/PROGRESS.md), [music API and history](docs/MUSIC-API-AND-HISTORY.md)
- `install.ps1` sets up a developer copy, `ui/build.ps1` bundles the interface, `build-installer.ps1 -CheckLayout` builds and tests the setup file.
- Tests: run each file in `musicle/tests` that starts with `test_`.

## Credits

Ranked model list and the idea of sizing a model to the PC: [all-uncensored-ai](https://github.com/51bodila/all-uncensored-ai) (MIT). Fonts: Onest and Martian Mono (OFL). Engine: llama.cpp (MIT). Model licences are in [docs/MODELS.md](docs/MODELS.md). Some voice and wake-word models are for personal, noncommercial use.
