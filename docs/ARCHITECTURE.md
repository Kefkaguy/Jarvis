# Architecture of Jarvis 3.0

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
| Web answers | `research.py` | Searching, reading pages, choosing passages, checking citations |
| Pictures and screen | `look.py`, `sight.py` | Evidence before names, the window in front, unknown programs, diary notes |
| Music taste | `taste.py`, `library.py`, `picker.py` | Genre, mood and energy of the library, picking from it |
| Time and calendar | `clock.py`, `agenda.py` | Facts about now, events, tasks, day plans, reminders (calendar.sqlite) |
| Mail | `mail.py` | Gmail over IMAP and SMTP, password locked with Windows' DPAPI |
| Hearing | `ears.py`, `hearing.py` | Qwen3-ASR 1.7B on port 18783, with GigaAM and Parakeet as second opinion and stand-in |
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

There is one running conversation, `App.thread`, kept in `chats.py`. The command page, the voice and the Conversations page write into it. After half an hour of silence the next words begin a new one. What he says first (a check-in) is only kept if somebody answers.

1. **Spoken words** go to `assistant.Brain.decide` with the last six exchanges. One constrained model call picks an action and writes the reply. `look_up` uses `research.brief`: one round of search, a spoken answer, the sources in the conversation.
2. **Typed words** go to `chats.answer`. `route` first writes down what is meant, complete by itself, then chooses: answer, search, deed or screen. Deeds go to the spoken path and their outcome comes back.
3. **Search** (`research.look`): up to three queries on Bing, Bing News and Wikipedia at once, results without the words of the query are dropped, the model picks up to four pages, they are read side by side, the best passages (5,600 tokens) stand beside the question. A second round only if the thing asked for is missing. `checked` removes or corrects a citation whose source does not hold the names of the claim.
4. **Pictures** (`look.py`): first facts and visible words, also from Windows' own text reader. A name counts only if it can be read. A search result counts only if a quote from the page, found word for word, describes at least two unusual things in the picture.
5. **Screen** (`sight.py`): begins with the wake word or the first typed letter, about one second, in its own slot. Private windows and password managers are skipped. Nothing from the screen reaches a search, only the name of an unknown program does. Every few hours one sentence goes to memory, never the picture.
6. **Lasting facts**: 25 seconds after the last word a quiet call looks for things worth keeping in the user's own words (`chats.reflect`).

The language server has four slots of 12,288 tokens: talking, tasks, looking and long answers, quiet work. Only the first two wait for each other.

## Hearing

`hearing.hear` asks Qwen3-ASR and the two small models at the same time. Qwen gets a list of names that may come up (`App.learn_names`: programs, songs, artists, appointments). Cohere Transcribe (`accents.py`, transcribe.cpp in the speech service) reads the same sentence as English. `settle` believes Qwen for clear English and for Russian that the small models confirm, otherwise Cohere. The other reading goes along as `also_heard`. The planner then writes `wants`, what was really said and meant, before it chooses an action. While music plays only the second around the name is sent, because the player is muted right after it.

## Time and calendar

The model never computes a date. It repeats the word for the day ("friday", "in 3 days", "the 14th of february"), and `agenda.which_day` finds the date. What he says about the calendar is built by `agenda.Words` from what was really written. Day plans come from the model as blocks, and code moves them around appointments. `clock.facts` and `clock.gap` give every prompt the time, the part of the day and how long ago something was said.

## Mail

The model reads mails without any tool in hand: it answers or writes a draft. Recipients come from the owner or from a sender line. Sending needs `told_to_send`, a separate check of the owner's own words, or the button.

## Music

`taste.py` studies new songs in the library ten at a time while nobody needs the model: genres of the artist from Wikidata, then genre, moods, energy and certainty from the model. A wish such as "something calm" is translated into the same terms and matched with the library first, then with public playlists. Songs copied through a Spotify or YouTube sign-in are marked in `from_accounts` and left out, because the rules of both services do not allow this use of data from their interfaces. Exports the user asked for, and public playlists, are studied.

## Intelligence core

`ui/src/core.ts`: 284 closed strands on a torus, 36,000 vertices in one WebGL draw call, 2,100 flowing grains. A pose (opening, twist, tilt, gather, tear and so on) belongs to each state and the core eases between them. While he listens or speaks, twelve frequency bands of the real sound bend the strands. Light mode uses 104 strands at half the frame rate. It stops when the window is hidden.

## Cards and tools

`chats.route` also decides `show`: whether a card belongs to the answer. `cards.py` fills a fixed form for sliders, charts, and questions. `pictures.py` makes drawings and schemes: the model names Unicode emojis and says sky, far, middle or front, code composes them from `pictures.zip`. `models3d.py` finds one of 311 models by its name, fetches it, shrinks it to one small texture and deletes it after an hour.

For everything else (`tool`) the model writes A2UI Express, the short form of Google's A2UI 1.0. `a2ui.py` is the catalogue, the grammar the engine is held to, the reader and the checks. It makes an A2UI `createSurface` message that `ui/src/a2ui.tsx` draws. A2UI's basic catalogue has no sums and expects a server behind every press, so Jarvis has his own (`jarvis:tools/1`) with sums, values that change at once, and finished parts (quiz, flash cards, lists, timer, 3D model). A mistake is told to the model once, then it tries again. Nothing in a tool can run code, load a picture or open an address. What was ticked is kept with the message (`Chats.keep_tool`).

## Memory of the models

`memory.py` sets after how many seconds a model rests. llama-server frees the graphics card and keeps only the process, and reads the file again when it is asked. The seven conversations share one context of 24,576 tokens, prompt caches are limited to 512 MB, and the listening models leave when nobody spoke for a while. Opening the orb or saying the wake word wakes them ahead.

## What he knows about the owner

Three parts. `brain.exe` (Rust, SQLite) keeps entries, projects, days and working times. `atlas.exe` (Rust, about 20 MB) finds everything by name, by words and by meaning: files, entries, conversations, projects, days. `mind.py` thinks.

- **An entry** has a kind (fact, taste, decision, unfinished, aim, manner), a source (told, talk, seen), how sure he is, until when it holds, the project it belongs to and the words it came from. States: in force, replaced, done, over, in doubt. Nothing is overwritten unseen.
- **Learning** (`Mind.reflect`), 25 seconds after the last word: every message gets a mark, the marked ones are written down in one sentence each. Then it is compared, in small questions: which entry is about the same matter, and only then whether it says the same or changes it. Checked in code: a number nobody said, a word that only stands in the examples of the question, a project name nobody used, a task that does not hold the thing that was named.
- **Projects are kept apart** (`Mind.fields`): an entry is compared with those of its own project and with those of none, never with those of another. When a sentence fits tasks in two projects, nothing is changed and the Memory page asks which one is meant.
- **Tasks** are active, paused, waiting, completed, abandoned or archived. After 45 days without a word a task is paused, which hides nothing, and it wakes when it is spoken of. Abandoned comes only from the owner's words or hand. Completed and abandoned ones go to the archive after half a year.
- **Projects in front** (`crawl::projects`, `Mind.discover`, `Mind.observe`): a file name in the title, else files that changed while this very window was in front, else the same window that said so before. A change counts after 90 seconds. Ten minutes without any sign, and no project is the current one (`Mind.now`), `Mind.recent` still knows it.
- **Manner** (`Mind.fit_in`), every 25 messages: twelve sides of how the owner talks, each with a rule and the messages that show it. Shown again it gets surer, no longer shown it fades. What the owner said stands above it, and what they threw out does not come back.
- **Recall** (`Mind.recall`): for each message the entries that matter, the project it speaks of or that is in front, decisions, unfinished things, earlier talks and days. Entries of other projects carry their project's name. It stands beside the message and not in the system prompt, so the prepared prompt stays valid.
- **Safety**: taking over an older memory happens in one step or not at all, and the file as it was stays beside it. A second copy is made each day (`safe`), a damaged file is set aside and the copy goes on. Forgetting deletes the copies too. A damaged index is made again from the folders.
- **In the background** (`think_back`), only while nobody waits and never waking a resting model more than every two hours.

## Finding files

`atlas` looks only into folders the owner allowed. First names and dates (30,000 files in 4 seconds), then the inside of documents, in a thread of the lowest priority, afterwards Windows reports changes. Files that only lie in the cloud are not fetched, files that look like keys or passwords are known by name only. Meaning comes from a table of half a million word pieces (`words.rs`), shrunk to one byte a number and mapped from the disk, so there is nothing to load. `finder.py` turns a sentence into a kind, a subject and a time. `shape.rs` makes the folders into 12,000 points in the form `morph.tsx` takes.

## Names he listens to

The keyword detector knows pieces of words, so any name can be written for it (`called.py`), without training. A new one is said by eight voices of the Kokoro file with different accents, in the speech worker, and everyday sentences are played against it. Less than half heard, and it is refused. What his hearing writes for it is kept as other spellings. His first name counts anywhere in a sentence, any other only when he is spoken to with it.

## Beside them on the screen

`learned.purpose` tells in the same small question that finds habits whether somebody wants to be shown something, asks about the screen, or wants to be told when something happens. `beside.py` connects the parts:

- `eyes.py` watches the window in front (off until switched on) and every window somebody waits for. A picture of 96 x 64 points is compared first. When it changed and rests again, the words are read and compared with those from before. New words are measured against the meaning of trouble (`atlas` op `alike`), and only what comes near goes to the model. What the model quotes must stand there. Kept in memory only.
- `guide.py`: one step at a time from the window as it is now. The step names a thing by its number in the list of what was read, so a mark never lands beside it. A click on the mark, a button, a word or another window leads to the next look. Five failures in a row end it.
- `overlay.py`: one clear sheet for each screen, which lets clicks through, takes no focus and is left out of screenshots.
- `monitors.py`: the screens and what lies on them, and the owner's list of programs to keep out of. That list holds for looking, reading, the live view, notes and pressing.

## Watching him work

`live.py` films the window he works in while a task runs, twice a second and only when something changed, and sends it to Jarvis' own page with his mouse and steps. Private windows are not shown and no picture is kept. Before a task ends, `agent.left` compares what was asked with what was done.

## The first questions

`ui/src/meet.tsx` asks, `you.py` turns the answers into sentences, interests and calendar entries. In the setup they are only kept in `about-you.json`, because nothing is installed yet. Jarvis applies them when he starts (`you.apply`). A second round removes what the first one made and nothing else. Who had Jarvis before is asked once.

Beside the questions twelve thousand particles turn from one object into the next (`ui/src/morph.tsx`). `tools/make_shapes.py` made the clouds once from the 3D collection, they lie in `shapes.zip`.

## Pictures and 3D from the internet

`finds.py` turns a wish into the names of things (one thing with more about it stays one), then asks Wikipedia, Openverse and, when that is silent, Wikimedia Commons for pictures, and Sketchfab for models. Only titles that hold every word count. Pictures are fetched from four known hosts, written anew as JPG into the `pictures` folder (250 MB, oldest first out, deleted with the memory). Sketchfab runs in a sandboxed frame, the only address `view.PLAYER` lets through, one at a time and only while it can be seen. `cards.lead` gives the sentence beside a card, no model writes it.

## Speaking and hearing

`mouth.py` runs the voice and Whisper in a process of its own that ends when it was not needed for a while, because those libraries never give memory back. `memory.let_go` closes model servers that have gone to sleep.

## Prompts kept ready

The model server runs with `--no-cache-idle-slots`. Without it every change between two kinds of question read the whole prompt again (0.15 s against 0.8 s).

## Habits and facts

Before the large decision two small questions are asked side by side: whether the message sets a rule, asks about one or neither (`learned.purpose`), and which habit it is about (`learned.meant`). Only that habit is put before the model, teaching is only possible when a rule is set, and questions are answered from the file (`learned.tell`). A new order comes on top of the old one unless they take it back.


`learned.py` follows the memory guides of Anthropic (look into memory first, keep it tidy, change instead of adding) and OpenAI (everything can be seen, corrected and deleted). Teaching asks the model three small questions one after the other: what the rule is, whether it belongs to a known habit, and what will differ each time. A habit is stored as programs, other orders, special cases and that open question. When its situation comes up, `Brain.routine` asks the open question, `learned.today` fits the programs to the answer, and the usual task carries it out. `learned.settle` decides for every new fact whether it is lasting, known or replaces another, and `tidy` asks the same about old entries.

## Work of his own (4.6)

- `jobs.py` carries out tasks with several steps. One call of the model plans them: each step has a place (`screen`, `files`, `online`, `words`) and the steps it needs. What does not depend on each other runs at the same
  time, at most one on the screen, one with files and two online, three in all, one while a game runs. Every change is written to `jobs.sqlite`, so a task goes on after a restart. A step that fails is tried three times, then the
  rest is planned anew once. No new step begins while the person speaks.
- Whether a file step is done is decided by the journal of `undo.py`: the model only names what the step asked for (moved, copied, written…), the code compares. Other steps are judged from what the tools reported.
- `undo.py` notes what `pc.py` changes. A task is one batch. Nothing is put back over something that is newer, and deleted things come from the Recycle Bin.
- `flows.py` keeps automations in `flows.json`: one trigger, conditions, one order. They start ordinary tasks, which wait for 45 quiet seconds before they use the screen. One that sets itself off more than 15 times in ten
  minutes is switched off. What was missed while the PC was off runs once, when it is less than twelve hours ago.
- `arrivals.py` watches names and sizes in Downloads and the Windows list of installed programs. `workspaces.py` keeps programs, folders, files and places of windows, never private programs and only parts of a command line
  that are existing files.
- `chores.py` connects all that with the voice, the conversation and the page `tasks.tsx`. `learned.purpose` has the kinds automation, background task, about his tasks and about a workspace.

## The PC itself (4.7)

- `access.py` is the one truth about places: the folders the file search reads are the folders he may work in. A step that needs another place raises `Confirm("place")` in `agent.py`, and the answer comes from three buttons (or words). “Always allow”
  adds the place or sets the permission to on. Windows, Program Files and ProgramData are never part of it, whatever was chosen. The question is part of `meet.tsx` and can be opened alone.
- Names are searched apart from meaning: `store::named` in `src/bin/atlas` compares every name in memory and never fills up with something similar. Exact, beginning, part, then close names, which are marked as such. Folders are entries of the kind
  `folder`. On a whole disk the places of Windows are left out and installed programs are known by folder name only.
- `tools_for` decides with one question whether a request is done on files or in a program. With files there is no keyboard and no mouse among the tools. Settings of the PC (`computer.put`) and questions about it (`computer.answer`) do not
  go through the worker at all: the model fills in a form, the code does it.
- `health.py` measures and reads the event log, `storage.py` weighs (`atlas --space`), compares byte by byte (`atlas --twins`) and tidies, `backups.py` writes only inside “Jarvis Backup” of the chosen place, `sounds.py` speaks to Core Audio,
  `display.py` to the screens over DDC/CI or WMI. `shellrun.py` holds the only way to call Windows programs, and values are never put into the text of a script.
- `computer.py` is the service `pc` for the page (`computer.tsx`) and looks once a minute for crashes, drives and backups that are due.

### Follow-ups on a file (4.7.1)

`chats.on_the_pc` is asked before habits and before the large routing question, with what he did last in view, because “in there” means nothing without it. Work on a file goes straight to the worker with file tools only. `chores.file_meant` lets the
model say what the file is called and looks up where it is. `agent.real` puts right a path with a made up user folder.

## Interface (4.8)

- `dock.tsx` holds what can be used: a card of the newest answer moves there by itself (`lively` says which sorts), `Place` draws it in the conversation as a card or as a word where it is now. The shell has a third column of the width `--side`.
- `themes.ts`: a theme is a set of colours. `style.css` uses names only, white and accent in parts through `color-mix`. A light theme turns the clouds of light round with a filter. Shaders and canvases ask `shade` and `colour`.
- `keys.ts` lists what can be done with keys. Those from any program are also in `companion.GLOBAL`, and a test holds both together.
- `companion.py`: the orb and the clear panel are painted by Qt and not by a second browser. The panel lets clicks through (`WindowTransparentForInput`), neither takes the focus, and both hide while something fills the screen.
- `widgets.tsx`: every panel has a `score`, the page shows the highest. `graph.tsx` draws what `desk.web` collects, its lines of near meaning come from the question `web` of atlas. `board.tsx` moves tasks with `mend`. `studio.tsx` and `room` in `scene.ts` are
  the 3D room. `charts.tsx` draws, `numbers_.py` reads files, `cards.changed` alters a chart without touching its numbers.
- `listener.py` sends `partial` while somebody speaks, one reading at a time and none in a pause.
- `Guard` in `ui.tsx` keeps a fault inside one page.
- `chats.on_the_pc` is asked for every message, side by side with the habits, with what he did and showed last in view. There is no list of words before it any more.

## Websites (4.9)

- `page.py` reads a page through Windows UI Automation: Chrome and Edge describe the whole page with its address, also what lies further down, in about 50 ms. Lines come out like a table, controls have numbers, links their address. Pressing and filling in go the same way, so the mouse of the person stays where it is.
- `surf.py` is one trip. `plan` settles which facts about which things are wanted, and each page fills that table. `holds` checks that a value stands on the page and belongs to that very thing. `onward` opens the page of the next thing by its link, without the model. `choose` compares in code. Several things are answered from the table itself.
- A press that changes something has to be one of the changes the person asked for (`CHANGES`, `AFTER`, `BRINGS`). After that the older check for spending, sending and deleting still comes. Passwords, codes and checks for being human raise `Stop`, which asks the person and goes on afterwards.
- The tool `chrome` of `agent.py` has `then`: what is to be done there. Searching uses `web.results` and no search site.
- `reading.py` takes the words of such a window from the page and no longer from its picture. `is_russian` sorts out look-alikes.

## Galaxy (4.9)

- `galaxy.py` keeps things, connections, places and the conversation in `galaxy.sqlite`. Every change writes how it was before into `past`, 120 steps. Texts go to atlas as the source `space`, and `mind.recall` brings them into every conversation. Rooms of the old workspace are taken over once.
- `galaxy_talk.py`: `WISH`, then `WHICH` (names with the first words under them), then only the form for what changes. “This” is always what is chosen, entries go and not their list, and something new only goes into what was named. `meant` decides for everything said elsewhere.
- `ui/src/galaxy.ts` is the space. Cards are real HTML behind the canvas, seen through holes cut by invisible planes, so that models stand before and behind them correctly. Only the 16 nearest things are unfolded, all others are points in one draw call. The sky is painted once.
- `ui/src/things.tsx` is what each kind shows, `pages/space.tsx` the page with the menu, the tools and the side.
- From outside only the players of Sketchfab and YouTube may open in a frame (`view.PLAYER`).

## Mindspace (4.10)

- The page is called Mindspace, the files keep their names. `galaxy.py.others` gives projects, tasks, decisions, aims and memories in the form of things. They stay where they are kept: places and what is hidden belong to the space alone, and taking one out of it forgets nothing.
- `assets3d.py` gets real models: Objaverse (files people gave to Sketchfab under free licences, by their Sketchfab number), Poly Haven, and the own list. The index of 798,372 numbers is fetched once (20 MB) and kept as a sorted table of 18 bytes each. Search asks Sketchfab for names, makers and licences and shows only what can be had. `light` makes textures smaller and leaves the shape alone. Files stay as long as they stand somewhere, up to 3 GB.
- `galaxy_talk.which` runs beside `WISH`. A full name needs no model, a whole sort is taken from the space, and what has neither a word nor a near meaning in common goes through `IS_IT`. Without a name or a choice only what was spoken of last may be changed. The page flies as soon as the thing is known (`moved`), the sentence comes later.
- `ui/src/galaxy.ts`: one instanced mesh per form, one draw call for all lights and one for all lines. Three places (`galaxy`, `focus`, `build`): focus moves things only for the time of looking (`away`, `goal`, `home`) and saves nothing. Cards are drawn twice as large and shrunk, so that letters stay sharp. `LOOKS` has the colours.
- `ambient.ts` makes all sounds itself. Off unless switched on.
