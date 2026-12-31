# Test results

Done on 31 December 2026 on Windows 11, Core Ultra 7 265F, 32 GB, RTX 5060 Ti 16 GB. All of it in isolated folders, with synthetic voices and a window beside the screen.

## Automated

59 tests in `musicle/tests`: downloads against an unreliable local server (pause, resume, restart, cut connection, damaged file, missing file, full drive, waiting parts), recommendation, hardware checks, conversations, backups, bridge, speech pieces, permissions, model discovery and switching, desktop companion.

## Installation

| Check | Result |
|---|---|
| Setup file into an empty folder, launcher starts with only what it brought | passed |
| Complete installation, 11 parts, 2.5 GB of real downloads | passed, 145 s |
| Diagnostics after it: engine, memory, voice, hearing, wake word | passed |
| Installed Jarvis starts, loads the model and answers | passed |
| Setup run again over that installation, data unchanged | passed |
| Uninstall removes the program | passed |
| Real download paused, process ended, continued | passed |
| One byte changed in a model file, Verify and repair | found and replaced |

The language model and the pointing model (7.9 GB) were linked in, not downloaded again.

## Speed

| | 0.3.1 | 2.0 |
|---|---|---|
| Speech service answers after start | 7.9 s | 2.9 s |
| First words can be spoken after start | 9.2 s | 5.0 s |
| Long answer (16 s of speech), until the first word | 4.3 s | 1.1 s |

Language model: 71 tokens a second with all 33 layers on the card, 12 with a game holding most of the video memory (19 of 33 layers). Hardware detection takes 0.5 s.

## Real application

A streamed answer with code and a table, a reminder made from a typed conversation, a spoken-path answer, first-meeting setup, all pages, and a stand-in microphone with "Jarvis" at the start and the end of a sentence and a sentence not meant for him.

## Bugs these tests found, all fixed

- A damaged download was fetched again without end.
- A finished download that waited for another part was started again, up to 13 requests for 2 files.
- "Answer again" could keep the old answer when two messages shared a time stamp.
- Two threads could collide while saving model facts.

## Not tested

- A real microphone and speakers, and how the owner's voice is understood.
- Steam, Chrome and other programs controlled from 2.0. That code is unchanged except for the permission check.
- Music and video playback in the new player on a real screen.
- Installing over the owner's real 0.3.1.
- AMD and Intel graphics, PCs without a graphics card, Windows 10.
- Switching to other language models than Qwen3.5 9B in daily use.
- Spotify and YouTube account connections.
