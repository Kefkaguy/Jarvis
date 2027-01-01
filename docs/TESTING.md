# Test results

Done on 31 December 2026 on Windows 11, Core Ultra 7 265F, 32 GB, RTX 5060 Ti 16 GB. All of it in isolated folders, with synthetic voices and a window beside the screen.

## Automated

59 tests in `musicle/tests`: downloads against an unreliable local server (pause, resume, restart, cut connection, damaged file, missing file, full drive, waiting parts), recommendation, hardware checks, conversations, backups, bridge, speech pieces, permissions, model discovery and switching, desktop companion.

## Understanding, 3.0

Measured on 31 December 2026 with Qwen3.5 9B on an RTX card, 65 to 70 tokens a second.

| Test | Result |
|---|---|
| 28 short or ambiguous messages (yeah, do it, it has, no something darker, two languages) | 28 routed as meant, 0.7 to 1.2 s each |
| "Can you search up best animes in 2026" | First word after 6 to 10 s, sources from Collider, CBR, Anime News Network |
| Spoken "look up when gta 6 comes out", then "and on which consoles" | 6 s, then 1.3 s from the conversation |
| A game thumbnail without a title | Says Roblox style, title not visible. A later search result was first taken for a match, which is why a quote is now required |
| "What am I doing right now", spoken | 1.0 s, from the window in front |
| "Play something calm", library of 200 songs | A calm song from the library, 3 s |

Mood and genre come from a language model that knows artists and titles, it does not hear the songs. Some judgements will be wrong. "Not for me" keeps a song away.

## Hearing, time and mail, 3.1

Made recordings, not a real microphone: 26 orders in quiet, and again with singing that stops shortly after the name.

| Wrong words | Before | Now |
|---|---|---|
| English, quiet | 27 % | 8 % |
| English, music fading | 45 % | 20 % |
| Russian, quiet | 10 % | 10 % |
| Russian, music fading | 39 % | 14 % |
| English read by a Russian voice, quiet | 64 % | 57 % |
| English read by a Russian voice, music fading | 58 % | 80 %, the old reading goes along as a second opinion |

"Jarvis, stop the music" was written as "Jarvis stopped the music" before. 0.13 s per sentence. 16 misheard or short orders: 15 lead to the intended action, the other one to a right answer. 18 wishes about days and times: 18 right. 15 answers to "shall I send it": 15 right. Mail was tried with invented mails only.

## Cohere Transcribe 2.0, 3.2

Same recordings. Wrong words, and orders without any mistake. The last column is `hearing.settle`, worked out from the readings of the first two.

| | Qwen3-ASR | Cohere | Both together |
|---|---|---|---|
| English, quiet | 8 %, 7 of 10 | 22 %, 5 of 10 | 8 %, 7 of 10 |
| English, music fading | 20 %, 6 of 10 | 25 %, 5 of 10 | 20 %, 6 of 10 |
| Russian accent, quiet | 55 %, 4 of 10 | 20 %, 7 of 10 | 37 %, 6 of 10 |
| Russian accent, music fading | 88 %, 1 of 10 | 49 %, 3 of 10 | 46 %, 3 of 10 |
| Russian, quiet | 6 %, 5 of 6 | knows no Russian | 10 %, 4 of 6 |
| Russian, music fading | 19 %, 3 of 6 | knows no Russian | 14 %, 4 of 6 |

Cohere took 0.4 s per sentence here, Qwen 0.17 s. Both beside the language model need 14.4 GB of a 16 GB card. The accent is a Russian computer voice reading English, so a real one should do better. The finished combination has not run inside Jarvis yet.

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

## 4.0

| What | Result |
|---|---|
| Pointing, 40 real buttons and links on eight websites | UI-Venus 1.5 2B 35 to 36, Qwen3.5 9B 33, Holo 3.1 0.8B 29, MolmoWeb2 4B 28 |
| Pointing, 4 unclear targets counted fairly | UI-Venus 2B 38, GUI-Owl 1.5 4B 38, Holo 3.1 4B 36 |
| A2UI with Google's own prompt and parts | 6 of 8 valid, none could calculate |
| A2UI with Jarvis' catalogue and grammar | 29 of 30 requests, 14 of them new, 2 to 6 seconds each |
| Reading Google's 36 example files | 32 the same as Google's compiler, the rest are forms for a server or updates |
| Whether a card, a deed or words are right | 24 of 26, and 28 of 28 of the owner's earlier phrases |
| Graphics card with the language model | 8.9 GB working, 2.1 GB resting (1.9 GB without Jarvis) |
| Normal memory of the language model | 6.3 GB before, 1.6 GB working, under 1 GB resting |
| Waking up | language 2.7 to 4 seconds, listening 1.2 seconds |
| Clearing calendars by voice | 8 of 8 and undo |
| Tasks with several parts, rehearsed | 7 of 7 |
| 3D models | all 277 downloads load, 67 KB in the middle |

Drawings (free SVG) were the weakest card: clumsy, and about 25 seconds. Since 4.1 they are put together from Fluent Emoji: 1.3 to 3.2 seconds.

4.1: live view 13 pictures a second instead of 2, about a third of one processor core. Choice of the card inside a conversation 24 of 24, the owner's earlier phrases 27 of 28.

## Not tested

- A real microphone and speakers, and how the owner's voice is understood.
- Steam, Chrome and other programs controlled from 2.0. That code is unchanged except for the permission check.
- Music and video playback in the new player on a real screen.
- Installing over the owner's real 0.3.1.
- AMD and Intel graphics, PCs without a graphics card, Windows 10.
- Switching to other language models than Qwen3.5 9B in daily use.
- Spotify and YouTube account connections.

## 4.2

| What | Result |
|---|---|
| The owner's sentences about coding, in the real app | taught, asked each time, game opens Claude and Roblox Studio, website only Claude |
| Calendar sentences about a day that is different | 9 of 9 |
| Facts worth keeping | 9 of 10, ten old entries tidied to two |
| One processor core with the window open | command page 46 to 27 percent, other pages 42 to 6, hidden 2 |

## 4.3

| What | Result |
|---|---|
| Rule, question about a rule, or neither | 38 of 38 sentences |
| Which habit a sentence is about | 37 of 39 |
| New order on top of the old one or instead of it | 14 of 14 alone, 5 of 6 while teaching ("only open X" kept the song once) |
| What is to be done, what is to be shown | 27 of 28, 34 of 34 |
| Speech service at rest | 0.09 GB, before about 3 GB |
| Model server | 1.4 GB awake, closed when asleep, starts in 2.6 s |
| Not tested | the real microphone, a real Roblox Studio, habits in Russian beyond single sentences |

## 4.4

| What | Result |
|---|---|
| Files by meaning, 25 questions in English and Russian over 19 invented files | 25 of 25 in first place |
| 30,000 generated files | names after 4 s, start and first search 0.1 s, search 1 to 75 ms, 20 MB of memory of its own |
| Two invented people, 24 and 20 messages: what is kept, replaced, finished, left out | all 24, all but the wedding folder of the second |
| What to show, 34 sentences | 34 of 34 |
| A new conversation: where did we leave off, what did I decide, what is my dog called | answered from memory |
| Not tested | a real disk of the owner, weeks of real use, working times over a real day, an upgrade of the owner's own memory beyond a made-up old database |

## 4.5

| What | Result |
|---|---|
| Six invented names, ten accents each | 55 of 60 with the strict detector, no false alarm in ten everyday sentences |
| How to, about the screen, tell me when, rule, other | 67 of 68 sentences |
| Messages of trouble by meaning, 22 and 22 ordinary ones | 20 found, 5 ordinary ones passed on, which the model then sorts out (7 of 8) |
| A guide through a drawn program, English and Russian | 3 of 3 steps marked right, end noticed, 2 s a step |
| In the real app on drawn windows: export, explain, selection, wait, full disk, private program | all answered |
| On real Windows with an own small window | selection read, clicks pass through, left out of pictures, focus stays |
| Not tested | real programs of the owner, more than one real screen, a real microphone with a new name, offers over a working day |

## 4.5.1, memory over a long time

`python tools/long_run.py FOLDER_WITH_EXES [OLD_BRAIN_EXE]` lives through this in half a minute, with the real Rust programs and a clock that is set forward. The first two parts also run with the unit tests.

| What | Result |
|---|---|
| A working day of eight hours with known truth, two projects, films, chat, a game, a break | the right project or none for 90 % of the day, a change is seen after 2 to 4 minutes, the end of work after 10 |
| Working times of that day | 165 of 169 and 93 of 95 minutes |
| Sixty days, 363 entries | none lost, long tasks paused and not gone, 122 KB |
| A file damaged in the middle | goes on from the copy, nothing lost |
| A memory written by the program of version 4.2, 300 entries with other alphabets | taken over letter by letter, the old file kept |
| Two projects with the same parts, every task state, with the real model | all right, twice in a row |
| Comparing facts | 15 of 17. A second pet can still replace the first one, which stays readable and can be brought back |
| The owner's real folders, one run with permission | 54,700 files, names after 3.5 s, 15 MB |
| Still open | weeks of real use by a person, the owner's own memory file, and a whole real working day |

## 4.6.0, work of his own

- `musicle/tests/test_tasks.py`, twelve checks without a model: parallel and dependent steps, retry and new plan, pause, resume, cancel, restart, proof from the journal, taking back (with the Recycle Bin, own files only),
  next times, conditions, runaway automations, missed times, downloads and installations.
- With the real model: looking two things up at once and writing them into a file (18 s), making a folder and moving two files, both taken back. Eight automations from sentences, one in Russian: all right. Telling 81
  sentences apart: 77.
- Workspace: a program moved back to its place, and opened again after it was closed (0.9 s), with one program.
- Not tried: real installers, the battery trigger, tasks that need many steps on the screen, several hours of running.

## 4.7.0, the PC itself

- `musicle/tests/test_computer.py`, twelve checks without a model, in an own folder only.
- With the real model in the real window: a part of a folder name, `12.txt` among sixty lookalikes, a name that does not exist; writing into a note by its name, adding looked-up links to it, the permission card and “Always allow”;
  seven settings in one or two sentences each, one in Russian; questions about speed, crashes, the internet and a game. 95 sentences told apart: 89.
- On this PC: sound devices and programs read, brightness read and set to the value it had, a window moved and put back, network, devices, 38 updates found, disk C: weighed in 55 seconds (two million files).
- Tests replace every key press, click and window change. An earlier run without that pressed real keys.
- Not tried: updating a program, emptying the bin, removing temporary files, letting go of a drive, switching to another sound device, a laptop screen, a second screen, indexing a whole disk.

## 4.7.1

- Ninety-two follow-ups told apart in four situations each: 90. In the real window, one conversation: note made in Obsidian, “Inside add 5 links…”, “Inside can you write 10 funny names”, “how do i allow it”, rename, add a line. All in the same note.
- Known: of five links several may lead to the same page when the search finds only one good list. Such an order takes about 45 seconds.
- `talk5.py` now replaces window placing, sound, brightness and starting files as well.

## 4.7.2

- One conversation in the real window, judged by the file and not by the answer: write, “do it again and write hehe”, “again”, delete the first line, replace everything, “undo that”. 116 follow-ups told apart: 111.
- `test_tasks.py` replaces a file and takes it back: the bin then holds two versions of one name, and the right one has to return.
- Pictures of the card during and half a second after a task, on the conversation page.

## 4.8.0, interface

- `test_interface.py`, eleven checks. One of them: no two functions of the page share a name, which had broken a page.
- In the real window: both sentences from the owner's pictures, folders, a chart from a file and its changes in three steps, the side with tabs, board, web, 3D room with three things, two themes, start, small window. Orb and panel shown for a second on the
  desktop, with their flags read back. 53 sentences told apart: 52.
- Not tried: words while speaking with a real voice, a second screen, dragging the orb, all shortcuts from other programs, a web with hundreds of points.

## 4.9.0, websites and the galaxy

- `test_surf.py` and `test_galaxy.py`, thirty checks without a browser, a window or a model.
- Websites with the real model in an empty Chrome of its own beside the screen, pressed without mouse and keys: three books with price, stock and number (22 s), version and open issues of three projects found by himself (24 s), dates of the last three Python versions, the cheapest of eleven books, a basket, the height of the Eiffel Tower over a search field. All values compared with the pages.
- The owner's sentence about the Roblox dashboard: he gets to the sign-in and asks for it. Behind it nothing was tried, because the test browser has no account.
- Galaxy in the real window: start, flying, unfolding, Shift A with a Sketchfab search, pulling, copying, deleting, grouping, undo, turning rings, a YouTube video, whiteboard, charts, light theme, side conversation, and the way there from the command page. 60 pictures a second.
- Wishes in the galaxy told apart: 26 of 30, whether something said elsewhere is about it: 24 of 26, both before the last corrections.
- Not tried: walking with the captured mouse, hundreds of own things, files of the owner, sound files, sizes and turning by hand with the rings.

## 4.10.0, Mindspace

- `test_galaxy.py` has twenty-six checks now, with finding, models and that nothing changes that nobody spoke of.
- In the real window: a flat TIE Fighter of 4.9 became a real one, Planet Earth, a pistol and a dragon were put there, flying with keys, pulling with the mouse and the wheel, the map, the three spaces, two looks, the light theme, red for a model. 59 pictures a second, also with 700 memories.
- Conversation: fifteen sentences in the window, among them both from the owner's pictures. About 2 seconds until he flies, 3 to 4 until he has answered.
- Not tried: looking with the captured mouse, turning and sizing by pulling the rings, the sounds by ear, orbit movement by hand, Poly Haven models in the window.
