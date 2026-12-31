# Musicle with Jarvis

## Install on Windows

Open `dist\Musicle-Setup.exe` on 64-bit Windows 10 build 19041 or newer, or Windows 11. Quit Musicle from the tray before upgrading. Setup creates one Start menu app and offers a desktop shortcut. This build is unsigned. The accompanying `.sha256` file is for checking the download.

Keep an internet connection during setup and allow roughly 20 GB free for a full installation. The installer sets up its own Python and Node runtimes, media player, local inference engine, speech models and music encoder. Windows may ask to install the Microsoft Visual C++ runtime. Some speech and wake models are limited to personal, noncommercial use.

Keep **Download the default Qwen chat and screen models** selected for built-in chat and screen support. If you already have a GGUF, you can uncheck this to skip about 7.5 GB. On a new installation without a selected model, open **System → Local AI** and turn one on. You can rerun setup to add the default models later.

The program lives under `%LOCALAPPDATA%\Programs\Musicle`. Setup logs download stages in `%LOCALAPPDATA%\DJKefka\setup.log`. If a download fails, rerun setup. Uninstall from Windows Settings to remove the app and private runtimes. The profile, music history and downloaded models under `%LOCALAPPDATA%\DJKefka` remain for reuse.

### Manage local models

**System → Local AI** scans common model folders and starts a cancellable search of accessible fixed drives the first time you open it each session. Search by model name, path, or source. **Add folder** remembers a local directory. **Refresh** rechecks known locations and memory estimates. **Scan drives** repeats the full search. The scan skips system and dependency folders, linked directories and cloud-only files.

The switches control one Jarvis chat model at a time. Turning one on loads it and tests a structured reply. If the test fails, Jarvis restores the earlier selection. Switching off unloads Jarvis's chat server, pauses wake listening and check-ins, and stays off after restarting. Your files remain in place. You can still use the music library.

Jarvis can load compatible GGUF files, including complete multi-file sets and compatible Ollama blobs. Some other weights are listed for reference. Unsupported formats and models over the estimated memory budget have a disabled switch. Other apps' running servers are shown separately and stay under their own control. Only enable models you trust.

### Build from source

Run `.\build-installer.ps1 -CheckLayout` in PowerShell with Rust and the Windows build tools installed. It builds the release brain, verifies the packaging downloads, checks file installation and removal in an isolated directory, and writes setup and its checksum under `dist`. The layout check skips runtime and model downloads. No user profile is included in the installer.

For the development environment, run `.\install.ps1` with uv, Rust, Node and FFmpeg available. Run `.\dj.ps1 setup` after changing Rust or Python dependencies. The development environment, release build and catalog live in `%LOCALAPPDATA%\DJKefka`. Set `DJK_HOME` to isolate another catalog.

## Musicle for Windows

Type a request or use Talk back to record. Click a suggestion to play it. Play and Pause control playback, Save adds to Favorites, and Video switches between the title and the embedded player. Type reopens the input. New mood starts a new conversation without interrupting the current song. Library holds imported music.

The Windows launcher starts musicle/runtime/desktop.py. The active player, local API, voice and recommendation code live under musicle/runtime. Fonts and their license are under musicle/fonts.

Open Musicle from the Desktop or Start menu. Closing the window normally keeps Jarvis running in the tray. Right-click the tray icon and choose Quit before restarting after an update. The player starts the local API on demand. Use the orb or wake word to talk. Wake detection, speech recognition and conversation run locally. System > Settings controls listening and follow-up time.

### Live desktop context and check-ins

In System > Settings > Voice, memory and reminders, live context and occasional offers are enabled by default. Jarvis refreshes the open programs and foreground app when you ask a question. Every 15 seconds he samples focus, keeping up to ten minutes in RAM. The background sampler reads app names without capturing window contents, chat messages or keystrokes. Explicit screen actions can still use local screen reading. Persistent activity tracking and workspace names have separate switches. Ask “What do you think I’m working on?” to hear the model’s interpretation. Tell him your task to correct it.

Occasional offers start after 30–60 active minutes and repeat at randomized intervals. Break reminders default to 60 minutes unless previously configured. Either can be switched off. Three minutes away reset the session. Jarvis defers these comments during an interaction, Musicle playback, and when Windows reports that notifications are unwelcome. A check-in generates speech only. Calls in other apps may go undetected.

Ask to find a file, a folder, or the directory containing an app. The orb lists up to 12 paths. Click one or ask to copy a numbered result. Optional automatic copying applies to a single exact match found. Near matches always require a selection. The search checks local fixed and removable drives for names, prioritizes personal folders, skips links and junctions, and reports partial coverage when interrupted by limits or access errors. The default time budget is seven seconds. Folder navigation works across accessible local drives. File reads, changes and executable launches retain their separate safeguards. New mood clears the last result list.

System > Local AI shows the requested GPU placement. After ten minutes without inference the app caps GPU offload at about half the layers, limited further by free VRAM. The remaining weights use CPU-backed memory, which Windows can page. The dense model uses every layer during inference. The server reloads to change placement, so the first active reply after idle may take longer. Quit releases the server.

### Playback

The desktop picker resolves the first track from the request. Musicle owns subsequent playback. The supplied archive's YouTube Music mapper, Up Next and Related fallback logic run under local Node. The native libmpv player streams separate audio and video using yt-dlp metadata. Streams stay in memory. Availability varies. Search terms and track IDs go to public music providers. Double-click a track to start a new radio queue. Heart and dislike affect future ranking for local01. Favorites and the library live in %LOCALAPPDATA%\DJKefka\dj-api\musicle.sqlite. This is local ranking from explicit feedback, without model retraining.

Paste a public Spotify playlist URL or URI into the DJ text box and press Enter, or select Import music → Paste Spotify playlist link. No client ID is needed for public links. Musicle reads the list Spotify makes available through its public embed, preserves order in Library, and searches YouTube in the background. Pending searches resume on launch. Double-click to play or retry. Re-paste a link to refresh membership and retry missing matches. Counts refer to entries visible in the embed, which can omit songs. Matches use artist, title, duration and version cues. They are not verified recording identities. Public imports do not train the model.

### Music accounts and personal recommendations

Open Connections > Library or Library > Import. Both account readers use browser sign-in with PKCE, a temporary loopback callback and read-only scopes. Each reads metadata for one session. No provider credentials or tokens are written to the project. Disconnect closes the list. Reconnect to refresh. The number of entries depends on provider access, unavailable recordings, quotas and permissions.

- **Spotify** requires an app client ID. Register `http://127.0.0.1:43821/callback` as the [redirect URI](https://developer.spotify.com/personal/documentation/web-api/concepts/redirect_uri), then enter the public ID in Musicle or set `SPOTIFY_CLIENT_ID`. Browse liked songs, saved albums, and owned or collaborative playlists. Filter to a playlist and save eligible likes and owned playlist credits to Library. Double-click an account result to open Spotify.
- **YouTube** requires YouTube Data API v3 and a [Google Desktop OAuth client](https://developers.google.com/identity/protocols/oauth2/native-app). Choose the downloaded JSON or set `YOUTUBE_OAUTH_JSON` to its local path. Keep it outside the repo. The reader lists liked videos and personal playlists. Clear the Music filter to see other categories. Double-click to open YouTube. This does not provide full YouTube Music listening history.
- **Personal listening history** accepts multiple CSV or JSON files with artist and title, including Spotify personal history exports and music entries in Google Takeout watch history. Choose Yes to enable learning from those files or No for library credits only. Plays under 30 seconds and entries marked skipped add no preference. Reimporting the same counts is idempotent. Overlapping files with different counts can still overlap in the profile. History stores credits and counts locally. Resolve a recording by choosing it in Library.

Account API results stay out of profiling and model training. See the [Spotify developer policy](https://developer.spotify.com/policy) and [YouTube developer policies](https://developers.google.com/youtube/terms/developer-policies/). With learning enabled, personal file counts influence broad requests, usual music and radio. Explicit requests and saved activity preferences take priority. Brain > Music memory shows the leading history entries and lets you clear learned associations without removing library credits or favorites.

Run lightweight offline checks with `& "$env:LOCALAPPDATA\DJKefka\venv\Scripts\python.exe" -B -m unittest discover -s musicle/tests -v`.

Rebuild on this provisioned PC using the existing setup, musicle/runtime/assets.py, Node 24, npm and .\build-musicle.ps1. The shortcuts start pythonw directly. musicle/runtime/install_media.py validates the Windows media runtime archive and installs youtubei.js outside the source tree. Voice assets, media runtime and user-supplied code need license review before redistribution.

## Streaming DJ v1.1

Start `.\dj.ps1 api` once, then `.\dj.ps1 talk --listener local01` in a second terminal. Use a stable pseudonym for feedback. Type a message or press Enter to start recording, Enter to finish and confirm or edit the transcript. /retry discards a recording. Capture stops at 30 seconds. The Windows client uses 48 kHz mono input and stereo output. /stop stops the music, /play 2 selects a queued track, /open 1 opens YouTube, and /quit closes the session. --quiet disables speech. --no-autoplay disables automatic music playback.

After dependency setup, use `& "$env:LOCALAPPDATA\DJKefka\venv\Scripts\python.exe" musicle/runtime/assets.py` to install the digest-pinned fast Qwen3 4B Instruct model and Kokoro ONNX voices. Keep llama-server and ffmpeg on PATH. English speech uses a local British Daniel/Lewis/George blend with light compression and reflections. Russian and English fallback use Piper. This is an original voice blend. Check model and voice licenses before distribution.

POST /v1/radio with the same bearer token as below. Send {"request":"Find something uplifting","listener":"local01","voice":true}. On follow-ups include session_id and the latest revision. The response is newline-delimited JSON. Read incrementally. POST /v1/radio/warm starts optional model warmup. Cold or idle model loading can delay responses.

- accepted gives the session and revision. reply includes text. speech includes base64 PCM WAV when enabled.
- play carries state.current, an independently playable YouTube link. Start the player here. queue carries a preliminary state.up_next. done carries the refined queue or a conversation-only state. Do not restart the current song on a queue update. Handle empty and error events. New revisions invalidate outstanding searches.
- POST /v1/radio/{sid}/pick with revision and track_id to select a queued track. Post finished, skip and listener feedback via the session events API. The console preloads the next stream metadata, decodes via FFmpeg into memory, retries an unavailable stream once and advances on completion. Only use playback where authorized. No stream is saved for training.
- YouTube receives public searches and media requests. Deezer receives artist and playlist searches. MusicBrainz receives date-filtered recording lookups. Model-generated queries can disclose request terms. Use /v1/sessions for offline use. Do not send the local token to music services.
- An initial small model routes conversation. Local 35B Kefich refines upcoming choices. Sources include multilingual playlists, timestamped mix credits, artists and related artists. Check basis, context_label, source_url and optional playlist_sources, reference_url and recording_url. These are associations. Dates can be upload-only, title script is a language proxy, and related artists do not establish song-level acoustic similarity.

## Blocking DJ compatibility API

Use the same localhost bearer token as the listening API below. The following routes use local Kefich instead of the offline command grammar.

- POST /v1/dj with JSON request, optional listener and optional limit (1–4) creates a live session. For example, send {"request":"I need music for a long drive"}. For follow-ups, POST /v1/dj/{session_id} with request and latest revision. The existing /v1/sessions/{session_id}/messages also routes live conversations to Kefich. Use long client timeouts for the 35B model. A cold start loads it on demand. The authenticated local llama-server sleeps after five idle minutes.
- Read reply, current, up_next and revision. A conversation may begin with no music. GET speech_url returns local speech WAV. POST /v1/transcribe with raw 16-bit PCM WAV (up to 30 seconds) returns request text for either turn. Audio is processed in memory using Whisper large-v3-turbo. Text replies are model-generated. Local voice models cover English and Russian. Other languages and mixed scripts can be mispronounced.
- Use the normal events route for playback feedback. For live picks, playback is an external YouTube watch URL. Open it separately, never forward the local bearer token to it. YouTube receives search terms derived by the local model and video metadata requests. Use the separate /v1/sessions endpoint for offline browsing. No music file is saved by the live integration.
- Both APIs use the same discovery and ranking pipeline. Candidate videos must report OK on a public watch page. The blocking routes wait for queue selection and a spoken introduction. For year filters, the service checks upload dates and sends public track credits to MusicBrainz. It prefers matching artist and title records inside the requested range and excludes known conflicts. If no match supports the era it may return upload-only results. Inspect earliest_match and recording_url. A listing can still be unavailable in the player's region. Neither language nor the original release is independently verified. Answers can be mistaken. Personal ranking uses track metadata, existing listener feedback and context, without requiring catalog audio.

Setup on this workstation uses the existing Kefich GGUF, llama-server, the local Whisper checkpoint and `.\dj.ps1 lab voices`. The two pinned Piper voices are en_GB-northern_english_male-medium (OpenSLR 83, CC BY-SA 4.0 dataset) and ru_RU-dmitri-medium (CC0 dataset). Model cards are installed under %LOCALAPPDATA%\DJKefka\dj-api\voices. Keep the research and voice licenses under review before distribution.

## v0.9 conversation and contextual learning

The existing sessions API now returns reply, speech_url and revision. Fetch speech_url with the same bearer token to play an English WAV from Windows System.Speech. The player handles music ducking, microphone input and speech recognition. No microphone is opened by the API. Spoken replies are generated on demand and do not play on the server.

POST /v1/sessions/{id}/messages with the latest revision and request. For example, send `{"revision":0,"request":"more energy"}`. Follow-ups retain prior language, years and context by default. Use "from 2010" for an exact release year, "2010s" for a decade or "any year" to relax the date constraint. A bare decade boundary is assumed to mean the decade and acknowledged. Pass year_from, year_to, context and other structured fields for precise control. Tracks accept year and contexts (an array of free-text playlist or use-case descriptions). Candidates without release dates are excluded for dated requests.

"Why this song?", "skip", "yes", "no", "more like this" and "I prefer [artist]" are supported controls. "Yes" or "more like this" records a like. "No" records a dislike and advances. "I prefer [artist]" selects an eligible song by the named artist and records a positive judgment. An app can also supply choice with an eligible track ID alongside request and revision. Unsupported phrasing is treated as a semantic refinement, not general-purpose conversation. A stale revision returns 409. Refresh before sending the next turn.

Supply a stable listener pseudonym to carry feedback across sessions. Explicit votes store the normalized artist name alongside the prior local fields. The conditional kernel now shares information across recordings and artists in proportion to request similarity. Era and language filter eligibility. Use DELETE /v1/listeners/{listener} to erase saved data. No vote or artist mapping is inferred from an example in development chat.

## Listening API

This is the primary app interface. Run `.\dj.ps1 api` from this directory on the provisioned workstation. It binds to loopback on port 8778. Use one process. All routes require the bearer token from `%LOCALAPPDATA%\DJKefka\dj-api\token`. Set DJK_API_TOKEN before startup to override it. Keep it in the trusted app backend. Each token holder can access all listeners, so use this only as a trusted local research service. DJK_PORT overrides the port and DJK_ORIGINS accepts comma-separated browser origins. No website. OpenAPI JSON is at /v1/openapi.json.

```powershell
$base = 'http://127.0.0.1:8778/v1'
$key = (Get-Content "$env:LOCALAPPDATA\DJKefka\dj-api\token" -Raw).Trim()
$headers = @{Authorization="Bearer $key"}
$body = @{request="I'm tired of everything. Play something Russian, but not too depressing."} | ConvertTo-Json
$session = Invoke-RestMethod "$base/sessions" -Method Post -Headers $headers -ContentType application/json -Body $body
$session.current
$event = @{event_id=[guid]::NewGuid().ToString(); track_id=$session.current.id; action='skip'} | ConvertTo-Json
$session = Invoke-RestMethod "$base/sessions/$($session.session_id)/events" -Method Post -Headers $headers -ContentType application/json -Body $event
```

### Integration contract

- POST /v1/intent previews rule-based parsing. The listener's stated condition is separated from the desired music. Send structured desired, avoid (string list), language (lowercase code), artist, energy and valence (1–9) to disambiguate. Mood targets are editable heuristics. A language request requires matching metadata. Catalog language and acoustic estimates can be wrong.
- POST /v1/sessions returns session_id, intent, current, up_next, revision and status. The request field is required. Optional limit is 1–15 including current. exclude accepts track IDs. Empty results return no_match or exhausted. Local research previews are short FMA excerpts, some under noncommercial licenses. The app fetches the relative playback URL at the server origin with authorization and can use byte ranges.
- For a player such as Musicle, use use_local=false and provide up to 150 playable tracks. Each needs id, artist and title. Send tags, language, energy, valence and source (catalog, history, search or playlist) when known. IDs must be unique, stable and outside the reserved fma: prefix. The player resolves the returned ID and plays the authorized recording. No app credentials or media URLs are required.
- POST /v1/sessions/{id}/candidates with a tracks array appends choices without interrupting the current pick. GET /v1/sessions/{id} reads the queue. POST /v1/search with terms searches public YouTube metadata. Providing search_terms on session creation runs that search concurrently. Poll the session for discovery.results. Only explicit search terms are sent. Resolve suggestions through the authorized player catalog before appending them. External search failure leaves local playback available.
- POST /v1/sessions/{id}/events takes track_id, unique event_id and action. Send started on playback and finished at completion. Finished, next, skip and dislike advance immediately. Like reranks upcoming choices. Reuse the event ID on network retry. Stale events return 409. Prefetch up_next but always use current from the latest response to advance.
- Without listener, votes stay in the session. An optional app-scoped pseudonymous listener ID enables local SQLite storage of track IDs, request and audio feature vectors, explicit judgments and recent play times. Raw requests stay in process memory. The ranker fits a request-by-track kernel ridge model on the last 100 explicit votes. Recent plays contribute a separate 24-hour repetition penalty. Skips affect only the session. DELETE /v1/listeners/{listener} erases that profile and closes its sessions. DELETE /v1/sessions/{id} ends a session. Sessions expire after an hour of inactivity and are lost on restart.
- GET /v1/health checks readiness. The API uses cached v0.4 research features and local E5. No catalog acquisition, chart scan or full waveform inference is required for a request. No calibrated compatibility accuracy has been established.

Example player request

```json
{"request":"Relax after work","use_local":false,"tracks":[{"id":"library-1","artist":"A","title":"First","tags":["melodic"],"energy":3},{"id":"library-2","artist":"B","title":"Second","energy":8}]}
```

## Local research tools

The original picker, training tools, checks and research documentation are installed separately on this PC in %LOCALAPPDATA%\DJKefka\lab. Use .\dj.ps1 --help, .\dj.ps1 research --help or .\dj.ps1 lab to see their commands. These optional tools require that local folder. The desktop application does not import it.

### Jarvis desktop assistant
The shortcuts start pythonw with musicle/runtime/desktop.py. Restart the local DJ API after upgrading for /v1/assistant/speak and direct radio plans. Build-musicle.ps1 compiles src/bin/brain.rs to %LOCALAPPDATA%/DJKefka/target/release/brain.exe. The desktop owns one Rust JSON pipe. assistant.py asks local Qwen3.5 9B by default (llama-server, loopback port 18781) for the reply and the action. picker.py chooses desktop songs from YouTube Music search and public playlists. Rust decides recall, controls, familiar starts and family gating. Musicle still provides follow-up radio. Voice uses a revised local Kokoro British blend with Piper fallback.
Persistent app tracking defaults off. Ctrl+Alt+J toggles push-to-talk. Optional 15 s foreground sampling ignores idle input after 3 min. Optional workspace names use standard Code/Cursor/Codium title format. Local SQLite in dj-api/brain-local01.sqlite holds daily estimates, activity-linked Musicle listens, explicit tastes and approvals. Spoken context lasts 12 hours and is kept as that day's session line. When it opens, Jarvis asks what you are working on (Settings can turn this off). Work > Activity shows apps and sessions per day, Work > Apps lists what is installed and open. Entries and whole sections can be removed. Conversation is in memory only. New mood exits family mode. Clear memory leaves library favorites alone. No chat capture or system-wide audio history.
Release build and changed Python syntax passed. Owner requested no runtime tests. Next verify live voice, mood clarification, an approved family queue, previous-day recall and context-dependent starts.

### Hands-free Windows orb
The default view is the supplied (1) particle design adapted in musicle/runtime/orb.js and orb.py using a local Qt canvas with a native channel. No HTML files or web service for UI. Musicle opens the existing player. Listener uses openWakeWord hey_jarvis ONNX with Silero speech boundaries, in-memory mono audio, local Whisper after wake, and a short follow-up window after conversational speech. Enabled on opening by request, toggle on the orb. Headphones recommended. No Discord integration. OpenWakeWord pretrained models are for noncommercial use. Settings control optional chat, tracking, reminders and music associations. Brain journal persists name, notes, chats and reminders in SQLite. Relative reminders require app open. Explicit Google search opens default browser. New build includes wake models via install_wake.py.
Personal voice opt-in requires approved Hugging Face access and local authentication for praharshbhatt/jarvis-f5-tts. Run .\install-jarvis.ps1 and restart DJ API. Isolated F5 inference dependencies in %LOCALAPPDATA%/DJKefka/f5, pyarrow 19.0.1 for NumPy 1.26.4. Gated files returned 401. British voice remains active. Release build, offscreen orb channel, generated hotword and F5 import passed. No complete app run. Live recognition, timing, navigation, name conversation, reminders, playback and F5 output still need owner testing. Javis OS voice turn policy and memory organization informed this implementation. Its full agent, terminal, commerce and integration platform is not ported.

### Unified orb player
The separate desktop player layout was removed. Surface owns one central view with a playback dock, queue/library drawer, native video overlay, and header navigation. Music lists load off the UI thread and render in batches. Particle text now uses a timed flat projection with the actual saved name and group names. WebGL batches points and falls back to Canvas on context loss. Explicit Google commands open browser results directly without the language model. Restart Musicle for desktop changes.
Offscreen native channel check found greeting, dock, queue and Connections navigation. Four search parsing cases passed. Offscreen D3D reported context loss, so a context-loss fallback was added. JS syntax passed. No full app launch, measured FPS, live Google, voice or playback test.

### Guided setup, listening and media
First launch or System > Settings > Personal setup collects a preferred name, interests, editable app suggestions and optional public Spotify or YouTube playlist. User confirms executable-to-activity mappings. Rust stores profile and maps foreground samples only when tracking is enabled. Public YouTube playlist seeds can inform broad music searches and radio. No model training on playlist data.
One 16 kHz listener handles manual and hands-free input with Silero endpointing. After each answer the microphone stays open for some seconds (Settings, 8 by default) without the name, and a yes/no check drops what is not meant for Jarvis. `musicle/runtime/hearing.py` writes speech down on the processor with GigaAM v3 (Russian) and Parakeet v3 (English). "Jarvis" works anywhere in an English or Russian sentence: a small detector reacts first and the transcript confirms the name. OpenWakeWord and Sherpa ONNX GigaSpeech handle Hey Jarvis and Hi Jarvis. Audio-first streams, on-demand video, ten-second lookup/start deadline per attempt and alternate stream retry. `musicle/runtime/agent.py` carries out PC and web requests step by step with the tools in `pc.py` (programs, files, system), `reading.py` (reads the front window as a list of words and buttons), `pointer.py` (a small model that finds icons), `screen.py` (captures, clicks and types), `chrome.py` (the listener's own Chrome and its accounts) and `web.py` (search, reading, weather). `localai.py` lists the models on the PC and switches between them, `russian.py` is the Russian voice. `musicle/runtime/apps.py` finds installed and open apps. `musicle/runtime/visuals.js` draws the particle sphere, orbits, dust and voice ring; `orb.js` holds the pages and controls.
Rust build, isolated profile, mock YouTube activity filtering, generated hotwords and four offscreen onboarding steps passed. Live microphone and real service playback not tested. No full app launch.

### Desktop discovery and player · 2026-12-21
- Library > Import and System > Settings > Personal setup accept multiple public Spotify and YouTube playlists. Choose activities per link. Failed links remain available to retry. The intro has original synthesized ambience, a saved mute setting and an on-demand visible app picker. Confirm mappings before tracking.
- Jarvis generates social replies locally. Current artist, era and game constraints take priority. Explicit requests bypass playlist seeds. Broad searches can use a small artist preference when learning is enabled. Public YouTube playlists inform ranking without training model weights. Musicle radio continues from the selected recording.
- Community searches compare multilingual public playlists and rerank real credits. Release dates use MusicBrainz with an exact iTunes credit fallback during outages or missing coverage. Store dates can reflect reissues.
- The orb player shares pending stream lookups with prefetch. Hover the artist after starting to see remaining lookup and player startup time. The active environment and build include matching yt-dlp EJS.
- Isolated checks with playlist access blocked returned shadowraze / juggernaut (4.28 s discovery + 2.14 s remaining stream lookup) and Serebro / Мало тебя (3.61 + 2.75 s with MusicBrainz returning 503). These are individual results, excluding speech and player startup. Muted offscreen check covered setup rows, Import and player width. No full desktop run, live playlist import, mic or audible playback check. Next verify hands-free conversation, mixed imports and playback on the listener's device.

### Voice interruptions and independent requests
- New wake and typed turns supersede old processing. Music pauses during listening, transcription, reasoning and speech. Previous playback can fade back during discovery. Manual pause survives voice focus. The app keeps recent conversation for dialogue and resolves follow-ups separately from standalone searches.
- Full Whisper large-v3 (06f233fe06e710322aca913c1bc4249a0d71fce1) is installed in the local Hugging Face cache. The API warms it when CUDA has over 5 GB free, with Turbo fallback. To install on another machine call voice.large_whisper(install=True) in the runtime environment. Recognition uses independent utterances and three beams on CUDA. No user audio is saved.
- In generated speech the model recognized Dota 2 and spelled Serebro as Cerebro. A spoken artist without a verified credit can try limited spelling alternatives with catalog and video confirmation. Typed requests retain original spelling. Synthetic checks cannot determine listener accuracy.
- Playlist discovery overlaps localization and metadata checks. Music can continue while a replacement stream is prepared. Single isolated Dota 2 and Serebro lookups took 5.61 s and 4.44 s including resolution, excluding speech and actual player startup. Focus checks covered interruptions, manual pause and release during search. Live microphone, room echo and audible timing need owner testing.

### Faster desktop playback and speech
- The model streams the search decision. Jarvis can immediately play one of several short English or Russian acknowledgments generated and voiced locally during startup. If no prepared audio is available, the first complete model reply starts synthesis. The desktop starts public catalog lookup when a complete, grounded artist or game arrives. Turn IDs invalidate late speech and switches.
- Adapted the supplied Musicle Web approach for Windows. A persistent YouTube Music session serves search and radio. Shared lookups cache public metadata for up to 15 minutes. Scene search uses independent playlist support before waiting on additional sources. Audio uses public HLS first with a direct fallback. Resolution metadata also supplies verification for the leading explicit pick. Direct URLs previously returned HTTP 403 even when extraction succeeded.
- One muted, paused mpv player buffers the next track in RAM. A replacement request can keep the old player active until the new stream is ready. Native video retains its separate playback mode.
- Focused checks from text submission including intent, public search and muted decoding measured 2.81 s for Serebro and 3.77 s for Dota 2. The ready-clip signal was 0.17 and 0.19 s. One track buffered 10.82 seconds and resumed in 47 ms. Mock handoff checked cancellation. These single samples exclude live microphone, transcription and physical sound output. No full app test.
