# Jarvis

A personal intelligence that lives on your own Windows PC. Say “Jarvis” in any sentence, in English or Russian, or write to him. He answers, plays music, opens programs, presses buttons, finds files, looks things up and remembers what you tell him. Language, vision, hearing and voice all run locally.

![Command centre](docs/images/command.png)

## Start

Run `Jarvis-Setup.exe`. The launcher looks at your PC, recommends a model, downloads and tests everything, and opens Jarvis. Details in [docs/INSTALL.md](docs/INSTALL.md).

## What is where

| Page | For |
|---|---|
| Command | Talking and typing, the running conversation, what is going on now |
| Conversations | The same conversations with files, pictures, history, search and export |
| Calendar | Appointments, to-do list, reminders, day plans |
| Mail | Gmail: reading, summing up, drafting, sending with your yes |
| Memory | Notes, reminders, activity, apps, music taste. View, change, erase, export |
| Music | Library, playlists, player, radio |
| Models | What he thinks with, measuring, discovering, adding, removing, repairing |
| System | Graphics card, processor, memory, services, storage, measured live |
| Settings | Voice, listening, personality, appearance, performance, privacy, permissions, updates |

Ctrl K searches everything. Ctrl 1 to 9 change pages. Escape returns to Command.

## Things to use

Ask for a calculator, a quiz, flash cards, a timer, a packing list or a chart, and he builds it into the conversation. Ask for a drawing or a scheme and he puts it together from finished pieces. Ask to see a planet, an animal or a molecule in 3D and turn it. While he works on your screen, the conversation shows his window, his mouse and his steps.

## Memory

The models rest on the SSD when nobody needs them and are back in about three seconds. Settings, Performance, Memory decides how soon: Fast after 20 minutes, Balanced after 3, Light after 40 seconds. Nothing about how clever he is changes.

## What he will not do

He asks before spending money, never types passwords or card numbers, does not solve human checks, and puts deleted files into the Recycle Bin. Under Settings, Permissions, every kind of action can be allowed, asked about or forbidden.

## The internet is used for

Music and videos, weather, downloads, and web searches when an answer needs them. Pictures you ask to see come from Wikipedia, Wikimedia Commons and Openverse, 3D models from Sketchfab, whose player runs in a closed frame in the conversation. They get only the words for what you want to see, and like any website your internet address. For that, Jarvis writes short search words from your question. If you ask what a picture shows, those words can describe it, the picture itself stays here. The names of programs he does not know and of artists in your library are looked up once. What he sees on your screen is never searched for or sent. Speech, conversations, calendar, files and pictures stay on this PC. So does everything he knows about you and your projects, and the index of the folders you allow him, which he only builds after you chose them. Files that look like passwords or keys are never read. Gmail is read directly from Google once you connect it, and its text goes only to the local model.

## Developers

- [Architecture](docs/ARCHITECTURE.md), [models and recommendation](docs/MODELS.md), [test results](docs/TESTING.md), [plan and progress](docs/PROGRESS.md), [music API and history](docs/MUSIC-API-AND-HISTORY.md)
- `install.ps1` sets up a developer copy, `ui/build.ps1` bundles the interface, `build-installer.ps1 -CheckLayout` builds and tests the setup file.
- Tests: run each file in `musicle/tests` that starts with `test_`.

## Credits

Ranked model list and the idea of sizing a model to the PC: [all-uncensored-ai](https://github.com/51bodila/all-uncensored-ai) (MIT). Fonts: Onest and Martian Mono (OFL). Engine: llama.cpp (MIT). 3D view: three.js (MIT), models by KayKit and Poly Haven (CC0) and Khronos samples, molecules from PubChem. Pictures: Fluent Emoji by Microsoft (MIT). Search by meaning: [potion-multilingual-128M](https://huggingface.co/minishlab/potion-multilingual-128M) by MinishLab (MIT). Tools are written in [A2UI](https://a2ui.org) by Google (Apache 2.0). Model licences are in [docs/MODELS.md](docs/MODELS.md). Some voice and wake-word models are for personal, noncommercial use.
