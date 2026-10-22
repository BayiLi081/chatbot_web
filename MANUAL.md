# Workstation AI: User Manual

A local web app for chatting with an Ollama model. It supports text and image chats, text attachments, skills, chat categories and summaries, and PDF projects with page citations.

This manual uses generic commands and placeholders. Replace `OLLAMA_HOST`, `OLLAMA_USER`, and model names with values for your own setup. Do not add personal hostnames, usernames, IP addresses, access tokens, or private paths to files you plan to share.

---

## Contents

1. [How it fits together](#1-how-it-fits-together)
2. [One-time setup](#2-one-time-setup)
3. [Starting and stopping the app](#3-starting-and-stopping-the-app)
4. [Chatting](#4-chatting)
5. [Attachments: images and text files](#5-attachments-images-and-text-files)
6. [Categories](#6-categories)
7. [Summaries of work and research chats](#7-summaries-of-work-and-research-chats)
8. [Projects: ask questions about your PDFs](#8-projects-ask-questions-about-your-pdfs)
9. [Skills](#9-skills)
10. [Library](#10-library)
11. [Where your data lives, backups and deleting](#11-where-your-data-lives-backups-and-deleting)
12. [Settings](#12-settings)
13. [Troubleshooting](#13-troubleshooting)
14. [Known limits](#14-known-limits)

---

## 1. How it fits together

```
Browser ──> http://127.0.0.1:8000 ──> this computer: Django app and local data
                                            │
                                            └──> configured Ollama URL
                                                 (direct, or through an SSH tunnel)
```

- The app listens on the local computer only. It has no login; do not expose it to a network.
- Chats, attachments, PDF projects, and installed skills are stored on this computer by default.
- The complete conversation and its attachments are sent to the configured Ollama server for each reply. Project questions also send retrieved PDF passages. Trust that server and check its logging/retention settings before sharing sensitive content.
- The page loads Markdown display libraries from jsDelivr. The CDN receives the browser's request and IP address. The app does not intentionally send chat text or files to the CDN, but CDN-delivered JavaScript runs in the page; use a trusted network or avoid sensitive content if you do not trust this dependency.
- Model servers, proxies, browser extensions, and backups may have their own data-handling behavior. “Local app” does not mean that prompts never leave this computer.

What each file in the repository is: see [README.md](README.md#files).

---

## 2. One-time setup

### 2.1 Install Python dependencies

Install Python 3.10 or newer, then from the repository folder create and activate a virtual environment.

Linux, macOS, or WSL:
```bash
python3 -m venv .venv
source .venv/bin/activate
python -m pip install -r requirements.txt
```

Windows PowerShell:
```powershell
py -m venv .venv
.venv\Scripts\Activate.ps1
python -m pip install -r requirements.txt
```

### 2.2 Set up Ollama

Install Ollama on this computer or on a trusted workstation, start its server, and pull a chat model:
```bash
ollama pull YOUR_CHAT_MODEL
```

For PDF search by meaning, also pull an embedding model:
```bash
ollama pull YOUR_EMBEDDING_MODEL
```

Choose a chat model with **tools** support to use skills and **vision** support to send images. Without an embedding model, PDF projects can use keyword search only. Model names vary; use names that exist in your Ollama installation.

If Ollama runs on another computer, create a local SSH tunnel in a separate terminal. Replace the placeholders with your own account and host; keep these values out of shared files:
```bash
ssh -N -L 11435:127.0.0.1:11434 OLLAMA_USER@OLLAMA_HOST
```
The tunnel forwards local port 11435 to Ollama's port 11434 on the remote computer. If you use a different local port, set `OLLAMA_URL` accordingly in [Settings](#12-settings).

### 2.3 Create your settings file

Copy the template and edit `.env` for your machine: set `OLLAMA_URL` (Ollama on this computer: `http://127.0.0.1:11434`; through the tunnel above: `http://127.0.0.1:11435`) and `OLLAMA_MODEL` to the model you pulled. `.env` is git-ignored, so your personal values stay out of the repository:
```bash
cp .env.example .env
```
On Windows PowerShell use `copy .env.example .env`. See [Settings](#12-settings) for every option.

### 2.4 Optional context size

For long conversations, files, or summaries, configure Ollama's context window according to its documentation and the available memory on the model server. A larger context uses more memory.

---

## 3. Starting and stopping the app

**Every session:**

1. **Open the tunnel** if Ollama is on another computer. Leave the SSH command from [setup](#22-set-up-ollama) running.
   ```bash
   ssh -N -L 11435:127.0.0.1:11434 OLLAMA_USER@OLLAMA_HOST
   ```

2. **Start the app** in another terminal from the repository folder. Activate the virtual environment first (every new terminal needs this). The app reads its settings from `.env` ([setup](#23-create-your-settings-file)):
   ```bash
   source .venv/bin/activate        # Windows PowerShell: .venv\Scripts\Activate.ps1
   python chat.py runserver
   ```

3. **Open** <http://127.0.0.1:8000> in a browser on the same computer.

**To stop:** press `Ctrl+C` in the app's terminal, and close the SSH session.

**After editing `chat.py` or `index.html`:** with the default `runserver`, Django restarts itself when `chat.py` changes. Reload the browser page to pick up `index.html` changes. Skills are re-read on every message and never need a restart.

> Keep the server bound to `127.0.0.1`. The app has no login; do not use `0.0.0.0` or expose it to a LAN or the internet.

---

## 4. Chatting

| Action | How |
|---|---|
| Send | Type, then **Enter** (or the ↑ button) |
| New line | **Shift+Enter** |
| Stop an answer | The ■ button (the send button while answering). The partial answer is kept. |
| Start a new chat | **✎ New chat** in the sidebar |
| Open an old chat | Click it in the sidebar |
| Delete a chat | Hover it in the sidebar, then **✕** (asks first) |

- **Answers stream in** as they are written and are formatted (headings, lists, tables, code blocks). Links in answers open in a new tab.
- **Thinking:** the model reasons before answering. Click **Thinking** above an answer to read its reasoning. The default thinking level is `max`, so a hard question can take a few minutes, especially the first one after the model loads.
- **Memory:** each message includes the whole conversation so far, so the model remembers earlier messages in the **same** chat. Different chats don't share memory.
- **Chat titles** come from your first message.

---

## 5. Attachments: images and text files

Use the **+** button or **paste** (Ctrl+V) into the message box. Click an attachment's thumbnail or chip before sending to remove it.

| Type | Accepted | Notes |
|---|---|---|
| Images | Any format your browser can read (PNG, JPG, WebP, GIF…) | Needs the model's `vision` capability |
| Text files | `.txt .md .csv .tsv .json .py .r .sql .tex .bib .log .yaml .yml .xml .html .js .ts .css .sh .ipynb` | Max **500 KB** each. The whole file is given to the model. |

PDFs and Word files can't be attached to normal chats. For PDFs, use a [Project](#8-projects-ask-questions-about-your-pdfs).

Attachments stay part of the conversation, so they are sent again with every later message in that chat. Many large images make each turn slower.

---

## 6. Categories

Every chat belongs to one category: **Work**, **Research**, **Life** or **Miscellaneous** (the default). The sidebar groups chats under these headings.

- **New chat:** pick the category in the **Category** menu at the top right *before* sending the first message. **New chat** keeps the category you were last in, so starting from a Work chat gives another Work chat.
- **Existing chat:** change the menu and the chat moves straight away. The menu is locked while that chat is answering.
- Chats created before categories existed are in **Miscellaneous**.

---

## 7. Summaries of work and research chats

The **Work** and **Research** headings in the sidebar have a **📝 Summary** button.

1. Click **📝 Summary** next to Work or Research.
2. Choose what to cover:
   - **All chats in that category, all time**
   - **Messages in a time range:** pick a start and end date. Only messages sent within the range are included, even from longer chats.
   - **Selected chats:** tick the chats you want.
3. Click **Generate summary**.

The summary is saved as a new chat called **📝 Work summary · …** (or Research) in that category, so you can ask follow-up questions in it. The history it was built from is attached as a file (`work-history.md` / `research-history.md`) that you can view in the [Library](#10-library).

What each summary covers:
- **Work:** main topics, decisions, action items and open questions, grouped by topic with dates.
- **Research:** research questions, methods and ideas, findings, papers or sources mentioned, and open questions or next steps.

Good to know:
- Earlier summaries are never included in new ones.
- Images are noted as `[image]` and attached files by name only; their contents aren't summarised.
- **Dates:** messages sent before this feature was added have no timestamp, so they are dated by their chat's last change and may fall in the wrong date range.
- **Size limit:** everything selected goes to the model in one go. With a lot of history (especially "all time"), it can exceed the model's context window and the oldest part is dropped. Use a time range or selected chats, and see [setup step 2.4](#24-optional-context-size).

---

## 8. Projects: ask questions about your PDFs

A project is a collection of PDFs. Every question in a project chat is answered **from those PDFs**, with citations that open the exact page.

### 8.1 Create a project and add PDFs

1. In the sidebar, next to **Projects**, click **+ New** and enter a name.
2. On the project page, click **⬆ Upload PDFs** and pick one or more PDFs.
3. Wait for *"Extracting text and indexing 2 of 5: …"* to finish. Each PDF is:
   - **Extracted:** its text is read page by page.
   - **Split** into overlapping passages of about 200 words. A passage never spans two pages, so every citation points to one page.
   - **Indexed** for keyword search, and embedded on the workstation for search by meaning.

The document list shows pages and passages for each PDF, plus warnings:
- *"keyword search only"*: the embedding model wasn't reachable. Install the configured embedding model on the Ollama server, then remove and re-upload that PDF.
- *"No text found… scanned PDF"*: the PDF is a scanned image with no text layer. OCR isn't supported, so run it through an OCR tool first (e.g. Adobe Acrobat's "Recognize text") and upload the result.

Click a PDF's name to open it, and **✕** to remove it from the project.

### 8.2 Ask questions

1. On the project page, click **New chat in project**. The chat header shows **📁 project name**.
2. Ask your question. For every question, the app:
   1. **Retrieves evidence:** it ranks all passages by keyword match (BM25) and by meaning (embeddings), merges the two rankings, and keeps the **top 8**.
   2. **Generates a grounded answer:** the model is told to answer **only** from those passages, and to say so if they don't contain the answer.
   3. **Links citations:** every claim is followed by `[1]`, `[2]`… Each number is a link that opens that PDF **at the cited page** in a new tab.
3. Under the answer, **Sources** lists the retrieved passages (document, page, opening lines). Click to expand.

A citation number with no matching passage (the model made it up) stays plain, unlinked text. Treat that claim with suspicion.

Project chats are listed under their project in the sidebar. They also have a category, and are included in Work/Research summaries if they're in those categories.

### 8.3 Tips for good answers

- **Make every question self-contained.** Evidence is retrieved for the current question only, so write *"What sample size did the Jakarta GPS study use?"* rather than *"and its sample size?"*.
- **Use the papers' own terms** (dataset names, acronyms, method names). Keyword search finds them reliably.
- **Check the citations.** Click through to the page before quoting anything in your own writing.
- Each answer only sees the evidence for **its** question, and older questions' passages are not re-sent. This keeps the model focused and within its context window.

### 8.4 Deleting a project

**Delete project** on the project page removes the project and its PDFs. **Its chats are kept** and move to their categories. Citation links in those chats stop working, because the PDFs are gone.

---

## 9. Skills

A skill is a set of instructions for a particular kind of task (e.g. how to summarise a paper). Installed skills are listed under **Skills** in the sidebar. One example is included: `paper-summary`.

### 9.1 Using skills

- **Automatically:** the model sees each skill's name and description. When your message matches one, it loads that skill's instructions and follows them. The answer shows **📘 Using skill: name**.
- **On purpose:** start your message with `/skill-name`, e.g. `/paper-summary` plus a screenshot of a paper. Clicking a skill in the sidebar types this for you.

### 9.2 Installing, updating and removing

- **Install:** click **+ Install** next to Skills and pick a `SKILL.md` file. If a skill with the same name exists, you'll be asked whether to replace it.
- **Uninstall a personal skill:** hover it, then **✕**. This deletes its user-data folder. Bundled examples are read-only in the app and do not show an uninstall button.
- **Edit a bundled example:** edit `skills/<name>/SKILL.md` in a code editor. This changes the shared repository copy.
- **Edit a personal skill:** install it through the app, then edit its `SKILL.md` under your user data directory (see [Where your data lives](#11-where-your-data-lives-backups-and-deleting)). Personal skills override bundled skills with the same name and are not stored in the repository.

### 9.3 Writing a SKILL.md

```markdown
---
name: meeting-notes
description: Turn rough meeting notes into minutes with decisions and actions.
---
Write the minutes with these headings: Attendees, Decisions, Action items (owner + due date), Open questions.
Keep each bullet to one line. Never invent names or dates that are not in the notes.
```

Rules:
- The file must start with the `---` header block.
- `name`: lowercase letters, digits and hyphens only (it becomes the folder name).
- `description`: one line saying **when** to use the skill. The model chooses skills from this line, so make it specific.
- Header values must each fit on one line.
- Below the header, write the instructions the model should follow.

Limits:
- Only `SKILL.md` itself is used. Other files in a skill's folder (references, scripts) are ignored, so Claude Code skills that run commands won't work here.
- The model can load at most 3 skills per answer.

---

## 10. Library

**🗂 Library** in the sidebar shows every attachment from every chat:
- **Images** as a grid. Click an image to open it full size.
- **Text files** as a list. Click a name to open it.
- Click the **chat title** under an item to jump to that chat.
- **✕** deletes the item **from its chat for good**. The model no longer sees it in later messages.

Project PDFs are not in the Library. Manage them on each project's page.

You can't delete anything from a chat that is still answering. Stop the answer or let it finish, then try again.

---

## 11. Where your data lives, backups and deleting

| What | Default location |
|---|---|
| Chats and attachments | `~/.local/share/ollama_web/chats/` |
| Projects, PDFs, extracted passages and search indexes | `~/.local/share/ollama_web/projects/` |
| Personal skills installed through the app | `~/.local/share/ollama_web/skills/` |
| Bundled example skills | `skills/` in the repository |

The default data directory is under the current user's home directory. Set `CHAT_DIR`, `PROJECT_DIR`, or `SKILLS_DIR` in `.env` to change the corresponding locations. On Windows, check the actual home directory and paths for the Python environment you use.

- **Sharing:** the default chat, project, and installed-skill folders are outside the repository, so normal Git commits do not include them. Avoid overriding these locations to a shared or synced folder if the content is sensitive.
- **What the Ollama server receives:** each message sends the entire chat history, including saved images and text attachments. Project questions also send matching passages from the PDFs. This is intentional so the model can answer; use only an Ollama server you trust. The server operator may have access to prompts, and server logs, backups, or monitoring may retain them.
- **Browser CDN:** Markdown libraries are loaded by the browser from jsDelivr. The app does not intentionally send chat contents to the CDN; see the CDN note in [How it fits together](#1-how-it-fits-together).
- **Backups:** chat and project folders contain private material and may be the only copy. Back them up only to a location you trust, e.g.:
  ```bash
  tar czf ~/ollama_web_backup_$(date +%F).tgz -C ~/.local/share ollama_web
  ```
- **Deleting in the app:** deleting a chat, attachment, PDF, or project removes it immediately. There is no recycle bin. Deleting files may not erase copies in backups or on storage devices.
- **Before sharing:** review `git status` and the files you intend to send. Never share `.env` files, private skills, data directories, logs, backups, or screenshots that contain personal information. `.gitignore` excludes common local artifacts but is not a substitute for reviewing an archive.

---

## 12. Settings

Settings live in `.env` in the repository folder, one `KEY=value` per line (start from `.env.example`). A blank or commented-out value keeps the default. Edit `.env`, then restart the app.

An environment variable set when starting the app overrides `.env` for that run, e.g. on Linux/macOS/WSL:

```bash
OLLAMA_THINK=high python chat.py runserver
```

| Variable | Default | What it does |
|---|---|---|
| `OLLAMA_URL` | `http://127.0.0.1:11435` | Ollama server URL (often the local end of an SSH tunnel); a local server commonly uses port 11434 |
| `OLLAMA_MODEL` | `qwen3:latest` | Chat model installed on the Ollama server; choose one with tools support for skills and vision support for images |
| `OLLAMA_THINK` | `max` | Thinking level: `low`, `medium`, `high`, `max`, `true` or `false`. The CLI's `xhigh` is **not** accepted by the API. |
| `OLLAMA_EMBED_MODEL` | `nomic-embed-text` | Embedding model used to search PDFs by meaning. If you change it, re-upload existing PDFs. |
| `CHAT_DIR` | `~/.local/share/ollama_web/chats` | Where chats are saved |
| `PROJECT_DIR` | `~/.local/share/ollama_web/projects` | Where projects are saved |
| `SKILLS_DIR` | `~/.local/share/ollama_web/skills` | Where personal skills installed through the app are saved |

To use a different port: `chat.py runserver 8001`, then open <http://127.0.0.1:8001>.

**Self-test** (doesn't need the workstation or the tunnel). Run it after any code change:

```bash
python test_chat.py
```

It prints `ok` when everything passes. Lines such as `Not Found:` or `Conflict:` are expected, because the test checks that bad requests are refused.

---

## 13. Troubleshooting

| You see | Cause | Fix |
|---|---|---|
| `ModuleNotFoundError: No module named 'django'` when starting | The virtual environment isn't active in this terminal | Run `source .venv/bin/activate` (Windows: `.venv\Scripts\Activate.ps1`), then start again |
| `Cannot reach Ollama at http://127.0.0.1:11435 … Is the SSH tunnel open?` | The tunnel isn't running, or `OLLAMA_URL` in `.env` is wrong | Open the tunnel ([section 3](#3-starting-and-stopping-the-app)) and send again. If Ollama runs on this computer, set `OLLAMA_URL=http://127.0.0.1:11434` in `.env` and restart |
| SSH exits immediately with `bind [127.0.0.1]:11435: Address already in use` / `Could not request local forwarding` | Another process is already using local port 11435 | Reuse the existing tunnel or choose another local port and update `OLLAMA_URL` to match |
| `Ollama error 404: … model not found` | The configured model is not installed on the Ollama server | Check `ollama list` on that server and set `OLLAMA_MODEL` in `.env` to an installed model, then restart |
| `Ollama error 400: invalid think value` | `OLLAMA_THINK` is set to something the API doesn't accept (e.g. `xhigh`) | Use `low`, `medium`, `high` or `max` |
| `Ollama error 400: … does not support tools` | The model lacks the `tools` capability, which skills need | Use a model with tools support |
| Error when sending an image | The model lacks the `vision` capability | Use a vision model, or send text only |
| `This chat is still answering. Stop it or let it finish, then try again.` | You tried to delete or recategorise a chat while it was answering | Press ■ or wait, then retry |
| PDF shows *"keyword search only"* | The embedding model wasn't available during upload | Install the configured embedding model on the Ollama server, then remove and re-upload the PDF |
| PDF shows *"No text found… scanned PDF"* | No text layer | OCR it first, then upload |
| `Could not read x.pdf as a PDF` | Damaged or password-protected file | Re-save or unlock the PDF and upload again |
| The model forgets the start of a long chat, ignores an attached file, or a summary misses older chats | The prompt is longer than the model's context window | Increase the context size on the Ollama server ([setup step 2.4](#24-optional-context-size)), start a new chat, or summarise a smaller range |
| Answers show raw `**markdown**` or the page looks broken | The laptop can't reach the CDN for the formatting libraries | Check the internet connection and reload |
| `Error: That port is already in use.` when starting | Something else uses port 8000 (maybe the app is already running) | Use the open app, or run `chat.py runserver 8001` |
| A citation opens the PDF at page 1, not the cited page | The PDF viewer ignores `#page=` | Use Chrome or Edge's built-in viewer, or use the page number shown in Sources |
| A citation link gives `{"error": "not found"}` | The PDF or project was deleted | Re-upload the PDF (the old answer keeps its text in Sources) |

---

## 14. Known limits

- **Single user, local only:** no login, and not meant to be opened from other devices.
- **One answer per chat at a time.** Different chats can answer in parallel, but the workstation may be slower.
- **Projects:**
  - Scanned PDFs need OCR first.
  - Figures and tables are only seen as whatever text they contain.
  - Retrieval uses the current question only.
  - Very large collections (many thousands of pages) will make each question slower, because every passage is re-read per question.
- **Summaries** send all selected history in one prompt (see the size limit in [section 7](#7-summaries-of-work-and-research-chats)).
- **Skills:** only `SKILL.md` is used, with one-line header values.
- **Not available:** regenerate or edit a message, copy buttons, code colouring, maths (LaTeX) rendering, a model picker, the sidebar on phone-width screens, and shrinking large photos before upload.
