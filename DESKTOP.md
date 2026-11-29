# PAI desktop app for Windows

PAI also runs as a Windows 10/11 (x64) desktop app: `PAI.exe` opens the same pages in a window, with no Python and no
server to start. The web app (`python chat.py runserver`) is unchanged.

## How it works

`desktop.py` starts Django from `chat.py` inside the app, served by [Waitress](https://docs.pylonsproject.org/projects/waitress/)
on `127.0.0.1` only (other computers cannot reach it), and shows it in a [pywebview](https://pywebview.flowrl.com/)
window that uses Microsoft Edge WebView2. The port is fixed per data folder (between 20000 and 29999), so the page keeps
its saved settings and microphone permission between launches; if another program holds it, PAI takes the next free one.
When the window closes, or even if PAI is killed, the server and its child processes (WebView2, a knowledge-graph build)
end with it. Only one PAI runs per data folder; a second start says so.

| What | Where |
|---|---|
| Program (one-folder build) | `PAI\PAI.exe` with its `PAI\_internal` folder: keep them together |
| Program (single file) | `PAI.exe`, which unpacks to a temporary folder each time it starts (a little slower) |
| Settings | `%LOCALAPPDATA%\PAI\.env` (created on first start; same settings as [.env.example](.env.example)) |
| Data | `%LOCALAPPDATA%\PAI\data` (chats, papers, to-dos, notes, calendar, Library, Places database) |
| Logs | `%LOCALAPPDATA%\PAI\logs\pai.log` |
| WebView2 browser data | `%LOCALAPPDATA%\PAI\webview` (cookies, the page's saved view settings) |

Nothing is written next to `PAI.exe`, so replacing it with a newer build keeps all data. When a newer build has to
upgrade the Places database, it first saves a copy beside it as `travel.sqlite3.before-upgrade-<date>.bak`.

To keep data elsewhere, set `DATA_DIR=` in `%LOCALAPPDATA%\PAI\.env`, outside OneDrive. `PAI_HOME` (an environment
variable) moves the whole `%LOCALAPPDATA%\PAI` folder; it is meant for tests.

## Requirements on the PC that runs it

- Windows 10 or 11, 64-bit.
- **Microsoft Edge WebView2 Runtime.** Windows 11 includes it, and current Windows 10 has it through Windows Update. If
  it is missing, PAI says so and opens the download page; install the *Evergreen Bootstrapper* from
  <https://developer.microsoft.com/microsoft-edge/webview2/>, then start PAI again.
- For the AI features: an Ollama server (by default `http://127.0.0.1:11435`, the SSH tunnel), or an API service such
  as OpenAI, Azure OpenAI or DeepSeek. Choose it in the app under **AI settings**, which saves to
  `%LOCALAPPDATA%\PAI\.env`. Paper search by meaning always uses Ollama's embedding model.
- Internet, as for the web app, for: Markdown display in chats and notes (marked and DOMPurify load from jsdelivr),
  voice recording's MP3 encoder and in-browser transcription, and the Places map, tiles and place search.

## Moving your existing data in

The desktop app starts with empty data. To bring over the data of the web app running in WSL, close PAI, then find
the Windows path of that data by running, in WSL, `wslpath -w ~/.local/share/ollama_web` (it prints something like
`\\wsl.localhost\Ubuntu\home\<your WSL user>\.local\share\ollama_web`; your WSL user name may differ from your
Windows one). Copy from that path in a **Command Prompt**:

```bat
robocopy "\\wsl.localhost\Ubuntu\home\<your WSL user>\.local\share\ollama_web" "%LOCALAPPDATA%\PAI\data" /E /R:2 /W:2
```

or in **PowerShell**, where the destination is written `"$env:LOCALAPPDATA\PAI\data"` instead. (`%LOCALAPPDATA%` works
only in a Command Prompt and `$env:LOCALAPPDATA` only in PowerShell; in the wrong one, robocopy treats it as a folder
name.)

Then copy the lines you use from the repository's `.env` (`OLLAMA_URL`, `OLLAMA_MODEL`, `OLLAMA_THINK`,
`OLLAMA_EMBED_MODEL`, and the `NOTES_PASSWORD_...` lines of protected Notes projects) into `%LOCALAPPDATA%\PAI\.env`.
Single projects can also move with **Export project** and **Projects → Import**.

## Building

On Windows 10/11 x64, from the repository folder:

```powershell
powershell -ExecutionPolicy Bypass -File build_windows.ps1
```

The script downloads a pinned portable CPython (3.12) from nuget.org into `%LOCALAPPDATA%\PAI-build` (nothing is
installed on the system), creates a fresh virtual environment with [requirements.txt](requirements.txt) and the pinned
[requirements-desktop.txt](requirements-desktop.txt), builds with [pai_desktop.spec](pai_desktop.spec), and runs each
build's self-check. It produces:

- `%LOCALAPPDATA%\PAI-build\dist\PAI\` (Stage A, one folder: copy the whole folder)
- `%LOCALAPPDATA%\PAI-build\dist-onefile\PAI.exe` (Stage B, single file)
- `build-versions.txt`: every package version in the build

Options: `-SkipOneFile`, `-SkipCheck`, `-WorkDir <folder>`. The build stays outside OneDrive on purpose: OneDrive
locks files while PyInstaller rewrites them.

Without building, `python desktop.py` runs the same desktop app from source (needs `pip install -r requirements.txt
-r requirements-desktop.txt` on Windows).

## Self-check

`PAI.exe --check` starts the app without a window and tests its main paths: page, icons and static files, the Places
page and database, saving and reading a to-do, uploading and downloading a project file with a non-ASCII name, an
encrypted project export, PDF text extraction and the knowledge-graph tool. It writes test records, so it only runs when
`PAI_HOME` points to a throwaway folder; results go to `<PAI_HOME>\logs\check.txt`, and the exit code is 0 when all
passed.

## Changes to the existing code

- [chat.py](chat.py): the settings file can be moved with the `PAI_ENV_FILE` environment variable (default unchanged:
  `.env` next to `chat.py`). The desktop app needs this because Notes passwords are saved into that file.

Everything else is new and used only by the desktop app: [desktop.py](desktop.py), [pai_desktop.spec](pai_desktop.spec),
[build_windows.ps1](build_windows.ps1), [requirements-desktop.txt](requirements-desktop.txt) and this file.

## Verification (15 Nov 2026, Windows 11 x64 build 26300, WebView2 157)

Run with the built executables, each on throwaway data folders whose paths contain spaces and non-ASCII letters:

- Both builds from `build_windows.ps1` in a fresh environment; both self-checks passed.
- The one-folder app copied to a new folder, with no Python reachable (`PATH` cut to Windows' folders, no `PYTHON*`
  variables): self-check passed. This PC has no Python installed apart from the build's own.
- A copy of the existing WSL data (11 chats, 7 to-dos, 5 PDF projects, Notes with 2 protected projects, Library,
  Places database): the app listed exactly the same records, with protected Notes hidden until unlocked.
- The window rendered the app; a real chat streamed from Ollama line by line (52 lines over 2 s) and was saved; a POST
  without the CSRF token was refused (403).
- The server listened on `127.0.0.1` only; the PC's network address was refused.
- **Export project** through the window: pywebview's Save dialog suggested `Example - PAI project.zip`, and the
  saved ZIP was complete. Imported in a second, empty data folder, the project opened with its paper and chat. (The
  Windows Open dialog was opened by a real click; the file was then handed to the page directly.)
- Notes **Record**: WebView2 asked "wants to use your microphones — Block / Allow". Allow was not pressed, so a
  recording was not made.
- Restart: data and the page's saved settings were kept, on the same port. A second start on the same data said
  "PAI is already running" and exited.
- Upgrade: an older Places database (migration 0009) with a trip was backed up, then migrated, keeping the trip. The
  single-file build opened the one-folder build's data unchanged.
- Shutdown: closing the window ended PAI in about 2 s with all WebView2 processes; after `taskkill /F` they ended too;
  the single file removed its temporary folder.
- Offline, with the CDN hosts blocked: chats list, To-do and Calendar worked; Markdown display failed, so saved chats did
  not open (as in the web app).

Not tested: a clean Windows PC or virtual machine, Windows 10, a PC without WebView2 (the message and download link),
building a knowledge graph in the built app (only the graph tool's start was checked, to spare the GPU), recording and
transcribing audio in the window, a project ZIP over 1 GB, and a full disconnection from the network.

## Known limitations

- Start-up: about 5 s for the one-folder build; about 16 s for the single file, which unpacks itself each time.
  Prefer the one-folder build. Sizes: 210 MB (folder), 76 MB (single file).
- Markdown display, recording, transcription and the Places map need the internet, as in the web app.
- The repository's `.env` is never bundled; each PC needs its own settings in `%LOCALAPPDATA%\PAI\.env`.
- No custom program icon yet (PyInstaller's default).
- Unsigned executable: Windows SmartScreen may warn on first start ("More info" → "Run anyway").
- DevTools (F12) are available in the window, as in a browser.
- Links that open in a new tab in the web app (paper PDFs, the knowledge graph) open in the default browser, at the
  same local address, while PAI runs.
