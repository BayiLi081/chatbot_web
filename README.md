# Workstation AI

A ChatGPT-style web page for your own [Ollama](https://ollama.com) models. It supports text and image chats, text-file attachments, reusable skills, chat categories with summaries, and PDF projects whose answers cite the exact page.

The app and your data stay on your computer. The model runs on whatever Ollama server you point it at: the same machine, or a workstation reached through an SSH tunnel.

## Quick start

You need Python 3.10+ and an Ollama server you can reach.

**Once:**

1. Install the dependencies from this folder:
   ```bash
   python3 -m venv .venv
   source .venv/bin/activate        # Windows PowerShell: .venv\Scripts\Activate.ps1
   python -m pip install -r requirements.txt
   ```
2. On the Ollama server, pull a chat model and an embedding model (used for PDF search):
   ```bash
   ollama pull YOUR_CHAT_MODEL      # tools support enables skills, vision support enables images
   ollama pull nomic-embed-text
   ```
3. Create your settings file, then open `.env` and set `OLLAMA_URL` and `OLLAMA_MODEL`:
   ```bash
   cp .env.example .env             # Windows PowerShell: copy .env.example .env
   ```
   Ollama on this computer: `OLLAMA_URL=http://127.0.0.1:11434`. Ollama on another computer: keep `http://127.0.0.1:11435` and use the tunnel below.

**Every time:**

1. Only if Ollama is on another computer, open the tunnel in a separate terminal and leave it running:
   ```bash
   ssh -N -L 11435:127.0.0.1:11434 YOUR_USER@YOUR_HOST
   ```
2. Start the app:
   ```bash
   source .venv/bin/activate        # Windows PowerShell: .venv\Scripts\Activate.ps1
   python chat.py runserver
   ```
3. Open <http://127.0.0.1:8000>. Stop with `Ctrl+C`.

**Check the install** without Ollama: `python test_chat.py` prints `ok`.

## Files

| File | What it is |
|---|---|
| `chat.py` | The server: all app logic (Django in one file) |
| `index.html` | The page you see in the browser |
| `skills/` | Bundled skills, one folder per group (`skills/<group>/<name>/SKILL.md`, e.g. `skills/research/research-gaps/`) |
| `test_chat.py` | Self-test; run it after changing the code |
| `.env.example` | Settings template; copy to `.env` (git-ignored) and edit |
| `requirements.txt` | Python dependencies |
| `MANUAL.md` | Full user manual |

Chats, projects and installed skills are saved outside the repository, in `~/.local/share/ollama_web/`.

## Learn more

[MANUAL.md](MANUAL.md) covers every feature, [all settings](MANUAL.md#12-settings), [troubleshooting](MANUAL.md#13-troubleshooting) and [privacy](MANUAL.md#11-where-your-data-lives-backups-and-deleting).

> The app has no login. Keep it on `127.0.0.1` and never expose it to a network. Never commit your `.env`.
