# Installing, updating, going back

## Install

1. Run `Jarvis-Setup.exe` and press Begin. It copies the launcher and its private Python, for this Windows account only.
2. The launcher looks at the PC, recommends a model and shows what it will download, about 9 GB.
3. Every part is downloaded, checked against its checksum, set up and tested. Pause whenever you like. After a crash or restart it continues where it stopped.
4. Launch Jarvis.

Needs Windows 10 19041 or 11, 64 bit, a processor with AVX2, 8 GB of memory (16 is better) and 14 GB of free space (25 is better). An NVIDIA card with 8 GB is recommended. AMD and Intel cards use the Vulkan engine, which was not tested on real hardware. The setup file is not signed, so Windows may ask before it runs.

## From 0.3.1

Run the new setup file over the old version. Memory, music library, chosen model and settings stay where they are (`%LOCALAPPDATA%\DJKefka\dj-api`), and models that are already there are not downloaded again. The icons are called Jarvis instead of Musicle.

## Update, repair, go back

Open **Jarvis Launcher** from the Start menu, or Settings, Updates in Jarvis.

- **Install from a file** checks a new `Jarvis-Setup.exe` against the `.sha256` beside it, makes a backup and starts it.
- **Verify and repair** reads every file in full and replaces only what is damaged.
- **Backups** hold memory, conversations, library, settings and program files. The last five are kept. Restoring saves today's state first.
- Logs: `install.log`, `desktop.log` and `launcher.log` in `%LOCALAPPDATA%\DJKefka\dj-api`.

There is no release server. An update address can be entered if you publish releases yourself: a page that answers with `{"version", "url", "sha256", "notes"}`.

## Uninstall

Windows Settings, Apps, Jarvis. Personal data and models stay in `%LOCALAPPDATA%\DJKefka` until you delete that folder.

## Developer copy

```powershell
powershell -ExecutionPolicy Bypass -File .\install.ps1
```

Rebuild the interface with `ui\build.ps1`, the setup file with `build-installer.ps1 -CheckLayout`.
