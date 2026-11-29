# PAI (Personal Assistant AI)

[中文说明](README.zh-CN.md)

A ChatGPT-style Windows desktop app for your own [Ollama](https://ollama.com) models. It supports text and image chats, text-file attachments, chat categories with summaries, PDF projects and learning hubs whose answers cite the exact page, reusable skills, a writing library that teaches the model your style, Places, calendar, to-do list and notebook.

The app and your data stay on your computer. The model runs on whatever Ollama server you point it at: the same machine, or a workstation reached through an SSH tunnel. `PAI.exe` opens the app in its own window, with no Python, terminal or server to start. The same code also runs in a browser from source ([below](#run-from-source)); the browser-only version is kept on the `webapp` branch.

![A project chat: the answer cites the exact PDF pages, offers follow-up choices, and lists the passages it used](docs/screenshots/chat.png)

## Quick start

You need Windows 10 or 11 (64-bit) and an Ollama server you can reach, or an API service (see **AI settings** below).

**Once:**

1. Build the app in PowerShell from this folder. It takes about 15 minutes and installs nothing on the system:
   ```powershell
   powershell -ExecutionPolicy Bypass -File build_windows.ps1
   ```
2. Copy the whole `%LOCALAPPDATA%\PAI-build\dist\PAI` folder somewhere permanent, such as `%LOCALAPPDATA%\Programs\PAI` (keep `PAI.exe` next to its `_internal` folder), and right-click `PAI.exe` → **Send to → Desktop (create shortcut)**. Don't run it from `dist\PAI`, because the next build overwrites that folder.
3. On the Ollama server, pull a chat model and an embedding model (used for PDF search):
   ```bash
   ollama pull YOUR_CHAT_MODEL      # tools support enables skills, vision support enables images
   ollama pull nomic-embed-text
   ```
4. Start PAI, open **AI settings** in the sidebar, enter the Ollama address and model, and click **Save and test**. Ollama on this computer: `http://127.0.0.1:11434`. Ollama on another computer: keep `http://127.0.0.1:11435` and use the tunnel below.

**Every time:**

1. Only if Ollama is on another computer, open the tunnel in a separate terminal and leave it running:
   ```bash
   ssh -N -L 11435:127.0.0.1:11434 YOUR_USER@YOUR_HOST
   ```
2. Double-click `PAI.exe`. Close the window to quit; the server stops with it.

The exe is unsigned, so Windows SmartScreen may warn the first time ("More info" → "Run anyway"). PAI needs the Microsoft Edge WebView2 Runtime: Windows 11 includes it, and PAI opens the download page if it is missing. The exe is a snapshot of the code, so after changing the code, build it again. Settings are saved in `%LOCALAPPDATA%\PAI\.env`, data in `%LOCALAPPDATA%\PAI\data`, logs in `%LOCALAPPDATA%\PAI\logs`; replacing `PAI.exe` with a newer build keeps them. The build also makes a single-file `%LOCALAPPDATA%\PAI-build\dist-onefile\PAI.exe` (76 MB, slower to start) for taking to another PC.

**AI settings** (in the sidebar) choose where the chat model runs: your Ollama server, as set up above, or an OpenAI-compatible API service, with presets for **OpenAI**, **Azure OpenAI** (its v1 API: `https://YOUR-RESOURCE.openai.azure.com/openai/v1`, with your deployment name as the model) and **DeepSeek**, or any other address. **Save and test** saves the settings and checks the model with a one-word question. With an API service, what PAI sends to its AI (see [AI_DATA_POLICY.md](AI_DATA_POLICY.md)) goes to that service under its terms; paper search by meaning still uses Ollama's embedding model. The API key stays on the server: the page never shows it again, and a new address forgets it. Ollama's thinking level applies to Ollama only. Check with `python test_ai_settings.py`.

[DESKTOP.md](DESKTOP.md) covers how the desktop app works, moving in data from the browser version, the self-check (`PAI.exe --check`) and known limitations.

## Run from source

For development, or on macOS and Linux: the same app in a browser, with Python 3.10+. Code changes apply when you restart it, without rebuilding.

```bash
python3 -m venv .venv
source .venv/bin/activate        # Windows PowerShell: .venv\Scripts\Activate.ps1
python -m pip install -r requirements.txt
cp .env.example .env             # Windows PowerShell: copy .env.example .env; then set OLLAMA_URL and OLLAMA_MODEL
python chat.py runserver         # or: python chat.py runserver 8080
```

Open <http://127.0.0.1:8000> and stop with `Ctrl+C`. Settings are in `.env` in this folder, and data goes to `~/.local/share/ollama_web/`, separate from the desktop app's. On Windows, `python desktop.py` (after `pip install -r requirements-desktop.txt` too) opens the same source in the desktop window instead. **Check the install** without Ollama: `python test_chat.py` prints `ok`.

## Files

| File | What it is |
|---|---|
| `chat.py` | The server: all app logic (Django in one file) |
| `index.html` | The page you see in the browser |
| `icons/` | The page's icons; `chat.py` serves only the names in its `ICON_NAMES` list |
| `skills/` | Bundled skills, one folder per group (`skills/<group>/<name>/SKILL.md`, e.g. `skills/research/research-gaps/`) |
| `skills/CATALOG.md` | Every bundled skill with its triggers and purpose; generated by `python chat.py catalog` |
| `test_*.py`, `test_*.js` | Self-tests: run `python test_chat.py` after any change, and a feature's own tests (named in its section below) after changing that feature |
| `.env.example` | Settings template; copy to `.env` (git-ignored) and edit |
| `requirements.txt` | Python dependencies |
| `desktop.py`, `pai_desktop.spec`, `build_windows.ps1`, `requirements-desktop.txt` | The Windows desktop app: entry point, PyInstaller spec, build script and its pinned extra dependencies |
| `DESKTOP.md` | Desktop app details and verification notes |
| `MANUAL.md` | Full user manual |
| `AI_DATA_POLICY.md` | Which app data each feature may send to the model; `AGENTS.md`, `CLAUDE.md` and `CODEX.md` point coding agents to it |
| `docs/screenshots/` | The screenshots in this README, taken with sample data |

Chats, projects and installed skills are saved on this computer only, outside the repository, in `%LOCALAPPDATA%\PAI\data` by the desktop app and `~/.local/share/ollama_web/` when run from source (set `DATA_DIR` to move them; keep them out of OneDrive and other synced folders).

## Learn more

[MANUAL.md](MANUAL.md) covers chats, projects, learning hubs, skills and the Library in depth, plus [all settings](MANUAL.md#12-settings), [troubleshooting](MANUAL.md#13-troubleshooting) and [privacy](MANUAL.md#11-where-your-data-lives-backups-and-deleting). Calendar, To-do, Notes, Daystreak, the Writing library and Continue with another AI are described only below.

> The app has no login. Keep it on `127.0.0.1` and never expose it to a network. Never commit your `.env`.

## Features

### Chats

Start with **New chat**, pick a **Category** (Work, Research, Life or Miscellaneous) at the top right, and type: **Enter** sends, **Shift+Enter** adds a line. Answers stream in with formatting; **Thinking** above an answer shows the model's reasoning, and the stop button keeps a partial answer. Each chat's title follows its topics and is rewritten after every answer. Attach images (needs a vision model) or text files of up to 500 KB with **+** or by pasting; PDFs belong in a project.

When a question is ambiguous and a good answer depends on a choice only you can make, the model asks one short question and offers two to four answers as buttons under its reply. Click one to send it, or type your own answer. Only the latest reply keeps its buttons.

To compact a long chat, use the compact button next to **+**: it turns amber as the chat nears the model's context window. `/compact`, optionally followed by what to keep, works at any time. The model then sees a summary instead of the earlier messages, which stay visible. **Summary** beside the Work and Research headings summarises that category (all chats, a date range, or chosen chats) into a new chat you can ask follow-up questions in.

The ◫ button collapses the sidebar to icons, and the page follows your system's light or dark theme. See [MANUAL.md sections 4–7](MANUAL.md#4-chatting) and [Compacting a long chat](MANUAL.md#compacting-a-long-chat).

### Projects and learning hubs

Projects are shared by name with **To-do**, **Notes** and **Calendar**: a project such as *PhD!* created in any of them shows up in all of them, and the **Projects** panel lists every one. Opening a project that so far has no papers gives it a papers page. Its page links to the **To-dos**, **Notes** and **Calendar** of the same name. Renaming or deleting stays within each feature; deleting a PDF project removes only its papers. Sharing a name never sends to-dos or notes to project chats.

**Move a project to another computer:** on a project's page, **Export project** downloads one ZIP with its papers (with their passages, embeddings and overviews), knowledge graph, chats, to-dos, Notes pages and files, and calendar events. A password-protected project asks for its password, and the ZIP is AES-encrypted with it: 7-Zip or WinRAR can open it, but Windows Explorer's built-in ZIP support cannot. On the other computer, choose **Projects → Import** and pick the ZIP; give the password if asked. The project then looks exactly as it did, with the same password. Import is refused, with nothing written, if that computer already has a project of the same name. Library collections and tags, learning hubs, Notes Ask chats and Daystreaks are not included. Embeddings only match when both computers use the same `OLLAMA_EMBED_MODEL`. Encryption needs `pyzipper` (`pip install -r requirements.txt`). Check with `python test_project_archive.py`.

A project holds up to 50 papers you ask questions about. Open **Projects → New**, then **Upload papers**: PDF, TXT, Markdown, HTML or EPUB files of up to 50 MB each (other formats are converted to PDF). The chat model renames each file from its first pages and gives each paper a structured overview with the `paper-overview` skill; every file is indexed for keyword and meaning search. Processing runs in the background: the page shows each step with a **Cancel** button, and offers to try files that failed again without uploading them again.

In **New chat in project**, each question retrieves the eight best-matching passages and the model answers from them. Citations such as `[1]` open the PDF at the cited page, and **Sources** under the answer lists the passages. **All PDFs** in the message box limits a question to the papers you tick. **Build knowledge graph** (using graphify) maps concepts and how they connect across the papers, and project chats can then search the graph. **Export paper overviews (JSON)** downloads every overview.

A **learning hub** is a project for one literature review. Each new paper gets a topic check against the papers already there (on topic, borderline or off topic). **Find sub-themes** groups the papers, **Open topic graph** shows the groups and the topics papers share, and `/research-gaps`, `/conflicting-findings` and `/related-work-draft` work across the whole hub. **Convert to learning hub** turns an existing project into one. See [MANUAL.md section 8](MANUAL.md#8-projects-ask-questions-about-your-pdfs).

### Skills

A skill is a `SKILL.md` file of instructions for one kind of task. With every message the model gets a catalog of the installed skills and their triggers, and loads the ones your request calls for; the answer names each skill it used. Start a message with `/skill-name` to force one; clicking a skill under **Skills** types this for you. **Skills → Install** adds your own `SKILL.md`. The bundled skills are in `skills/<group>/<name>/SKILL.md` and are listed with their triggers in [`skills/CATALOG.md`](skills/CATALOG.md); after changing one's header, run `python chat.py catalog`. [MANUAL.md section 9](MANUAL.md#9-skills) describes the file format.

### Library

Open **Learning hubs → Library** to organize chat images, text attachments and project papers with Zotero-style collections and subcollections. Use **Add PDF** to upload a PDF directly into the selected collection (or choose another destination in the dialog), up to 50 MB. **Extract paper metadata with AI** is enabled by default: it reads only the uploaded PDF’s opening text pages to fill missing title, authors, year, publication and DOI. Turn it off for a local-only upload. In item details, use **Fill missing metadata with AI** to retry or process an existing Library PDF, and expand **AI extraction evidence** to check quotes and page numbers. Review AI results; existing details are preserved and unsupported fields remain blank. To use a Library PDF in a learning hub or project, choose **Add from Library**, filter by collection or search, select the PDF and click **Add**. New Library PDFs then run the normal AI document processing; collection names, tags and item details stay out of AI inputs. File an item in several collections, drag selected rows onto a collection, add tags in bulk, and filter by type, tags or text. **Unfiled Items** and **Starred** help manage reading lists. Select a title to edit its local title, author, year, publication, DOI and notes, or open the original file and source. Removing a collection keeps its files. Organization is saved in `DATA_DIR/library.json` and never calls AI. See [MANUAL.md section 10](MANUAL.md#10-library).

### Places

Open **Places** in the sidebar to save global map pins with visit dates, activities and impressions, independently of your trips. Click the map or add a place by coordinates; select a saved place to edit or delete it. Below the map, create multi-city itineraries and plan activities, transport and accommodation. Places and trips are stored locally in `DATA_DIR/travel.sqlite3`. Location searches go to OpenStreetMap Nominatim and map tiles to Esri; place notes are not sent to these providers or to AI. **Inspire Me** sends only the selected city name to PAI's configured chat model after you click it. See [MANUAL.md section 4](MANUAL.md#4-chatting).

### Calendar

Open **Calendar** in the sidebar to create, edit, or delete events. Switch between Month, Week, Day, and Agenda views, navigate with Today and the arrows, or search titles, locations, and descriptions. Click a date to add an event, or click an event to edit it. In a new event, type a plain-language description (for example "lunch with Mei next Fri 1pm at Tiong Bahru") and press **Fill with AI**: the model fills in the form, and you check it before saving. Events support colors and all-day or timed date ranges. All-day end dates are exclusive: a one-day event on October 25 ends on October 26.

![Calendar month view with events, lunar dates under each day, and yellow to-do and red deadline markers](docs/screenshots/calendar.png)

Every project has its own calendar: pick it in the calendar menu beside the view picker, or use **Calendar** on the project's page. It shows the project's dated to-dos and the events whose **Project** field names it; new events made there get that project. **All calendars** shows everything, and an event without a project shows only there.

Events are saved in `DATA_DIR/calendar.json` and timed events use the browser’s local time zone. This is a local calendar; Google account sync, invitations, and notifications are not included. Run `python test_calendar.py` to check the event API.

Recurring events offer daily, weekly, monthly, and yearly repeats, with an optional end date. Monthly and yearly repeats can use **Chinese lunar (農曆)** dates based on the selected start date. With Chinese lunar chosen, pick the **農曆 month and day** directly: the start moves to that date in the start's year, so there is no need to look up the Gregorian date. Monthly lunar repeats include leap months; yearly lunar repeats preserve the exact month, including its leap-month status. Missing dates are skipped. Editing or deleting a recurring event affects its entire series. Lunar dates come from the Hong Kong Observatory's official Gregorian–Lunar conversion tables, built into the page for 19 February 1901 to 8 February 2100 (lunar years 1901–2099) and checked day by day against an astronomical calculation; dates outside that range show no lunar date. The browser's own Chinese calendar is not used, because it is a day off in some months (for example, it puts the 2027 Lunar New Year on 7 February instead of 6 February). Run `node test_calendar_recurrence.js` to check recurrence calculations.

![New event in the dark theme: Fill with AI turned 爸爸生日每年农历9月15 into a yearly Chinese lunar event on 九月十五](docs/screenshots/calendar-lunar.png)

### To-do

Open **To-do** below Calendar in the sidebar. Capture tasks in Inbox, schedule them for Today or Upcoming, keep available work in Anytime, and save ideas in Someday. Today includes tasks with overdue start dates or deadlines, with a separate evening section. Completed tasks appear in Logbook; uncheck to reopen. Deleted tasks go to Trash, where they can be restored.

Use quick entry to add a task, or open **New to-do** and describe it in natural language, then click **Fill with AI** to draft its title, dates, notes, project, tags, and checklist. Review the draft and click **Save**; only the description you typed and your browser's local date are sent to the configured AI. You can also use the editor for notes, progress and collected information, a project, an area, tags, checklists, start dates, and deadlines. Progress appears below the task and can be found with search; its latest 1,000 characters are sent to AI only for the weekly briefing below. Type a project name to create a project; projects appear in the task navigation once a task is saved. Search the current list by title, notes, progress, project, area, tags, or checklist text. Notes are written in Markdown and fold out under their task in the list: click **Notes** to show them. A search that matches a task's notes unfolds them. Tasks are stored locally in `DATA_DIR/todos.json`. Check with `python test_todos.py` and `node test_todo_views.js`.

The **Your week ahead** briefing appears first in To-do and uses the configured AI to recommend the most urgent task and next actions for the following seven days, taking into account each task's notes and the latest 1,000 characters of its Progress. It is generated on the first visit each week and cached in `DATA_DIR/todo-weekly-summary.json` until the next Monday, based on the browser’s local date. Task edits, completion, and page reloads do not regenerate it midweek. The card shows its date range and next refresh date. If the model is unavailable, tasks remain usable and the summary can be retried.

After reading the briefing, click **Update progress with AI** in its card and describe what you did this week in your own words, e.g. *Finished the slide outline, Mei reviews it Thursday; found two papers on urban heat*. **Draft updates** turns it into a table with one row per matching task: the task, its current progress and the progress to add. Edit or untick any row, click **Update tasks** and confirm. Each ticked entry is then added, dated, to the end of that task's Progress; nothing changes before you confirm. Click **Regenerate summary** afterwards for a briefing that reflects the new progress. Only what you typed and your active tasks' titles and projects are sent to AI, not notes or existing progress.

![To-do: the Your week ahead briefing above the Upcoming list](docs/screenshots/todo.png)

Dated to-dos also appear in Calendar as all-day markers: **yellow** for the start date and **red** for the deadline. A task with both dates shows both markers, including when they share a day. Click a marker to edit or complete the original task; calendar markers update when saved. Completed or trashed tasks are hidden. All calendar views include task markers and search covers their titles, notes, projects, areas, and tags. Run `node test_calendar_todos.js` to check the link.

### Notes

Open **Notes** in the sidebar for pages organised as in OneNote: **projects** hold **sections**, and sections hold **pages**. Quick drafts go under **To be classified** until you file them. Pages are written in Markdown and save as you type; **Preview** shows them formatted, and clicking the preview goes back to editing. To file or move a page, type a project, and optionally a section, into the breadcrumb above its title; existing note, to-do and PDF project names are suggested. As in OneNote, **New project** and **New section** start with an untitled page. The search box covers every page.

**Project files:** open a page in a project and expand **Project files** to upload one or more files (up to 50 MB each). Every page in that project, across all sections, shares the same file list. Use **Cite** to insert a Markdown link at the cursor; **Preview** makes the link clickable: PDF citations open a popup PDF viewer with **Download** and **Close** controls; other files download. Closing the viewer, changing pages or leaving Notes releases the temporary preview, and locking a project closes its viewer. **Download** saves the original file. **Delete** removes it for the whole project and leaves existing citations as broken links. Files stay with their project if a page is moved or deleted; citations to the old project cannot be downloaded from a moved page. Use a new citation from the destination project's file list. Drafts must be filed in a project before uploading. Files are stored locally in `DATA_DIR/notes_files/`, with metadata in `DATA_DIR/notes_files.json`; include both when backing up. Project locks protect file listing, uploads, downloads and deletion, and file responses are not cached. Uploaded files are not encrypted on disk. **Ask** sends the selected notes' text, including written citation links. In that chat the model can open a cited file when your question needs it, and a **Read file** chip shows each one it reads. It reads only files the notes link to, never while their project is locked, and never indexes them.

**Voice recording:** click **Record** above the page list to record from the microphone; click **Stop** to finish, or it stops by itself after 30 minutes. The recording is saved as an MP3 project file of the project open when you started, or of **Unorganised** when started from *To be classified*, named `YYYYMMDD-HHMMSS-Project-NN.mp3` (NN counts that project's recordings of the day). Use **Move** in the file list to file it into another project. Recording needs `localhost` or https, and the browser warns before closing the tab mid-recording. If saving fails, the MP3 is downloaded instead.

**Transcribe:** audio project files (MP3, WAV, M4A, OGG, WebM, FLAC) have a **Transcribe** button. Type the language spoken (for example *English* or *Chinese*; blank means English). A Whisper model then turns the speech into text inside your browser. The audio is not sent to the AI server or anywhere else. The first time, the browser downloads the model (about 150 MB, from Hugging Face) and keeps it cached. Transcribing takes a while, roughly 5–15 minutes for a 30-minute recording; a browser with WebGPU is faster. Keep the tab open; progress shows under **Record**. The transcript is saved as a new page, *Transcript …*, in the audio's project, beginning with a link to the recording.

**Protect project:** choose **Protect** under a project to set an optional password. Click a locked project to unlock it; use **Lock** to lock it again, or **Change password** / **Remove password** while unlocked. Leaving Notes, refreshing, or reopening the page locks protected projects again. Locked pages are excluded from search and rejected by the server API (HTTP 423). Passwords are saved as salted PBKDF2 hashes in `.env`; unlock keys stay in memory. This is a local project lock; note files themselves are not encrypted.

**Export** on a page downloads it as a Markdown file named after its title. The file starts with YAML front matter giving the title, project, section, location, created, last-edited and export times, and source, so the page keeps its context in other tools or when you hand it to another AI.

**Ask project**, **Ask section** and **Ask page** open a new chat with that project's, section's or page's notes attached as one Markdown file, so you can ask the model anything about them, with follow-ups. A chat asked from a password-protected project shares its password: the sidebar lists it as 🔒 *Notes chat · project*, it opens only after you enter the project's password, leaving it locks it again, and it stays out of the Library and category summaries. Nothing is sent until you send a question, and other notes never are; drafts under *To be classified* are asked one page at a time. Notes bigger than 500 KB in total are asked a section or a page at a time.

![Notes: projects and their sections, the Thesis project's pages with Ask project, and a page with a Markdown checklist and Ask page](docs/screenshots/notes.png)

Notes are stored in `DATA_DIR/notes.json` and go to the model only through Ask. Run `python test_notes.py` and `node test_notes.js` to check them.

### Writing library

Click **Chat in my writing style** to start a chat that follows your saved profile on every reply. The mode remains active when you reopen that chat; ordinary new chats keep their normal behavior. Generate a style profile first to enable this button.

Open **Writing library** in the sidebar and add papers, theses or reports you wrote yourself (PDF, Word `.docx`, TXT, Markdown, LaTeX, HTML or EPUB). The chat model reads them with the bundled `writing-style-profile` skill and writes a style profile: voice, sentences, paragraphs, vocabulary, citation habits, signature moves with quotes, and what to avoid. The profile is shown on the page and rewritten whenever you add or remove a sample; **Update style profile** rewrites it after the model was unavailable or you changed the skill. The profile is written in the background: the page shows progress with a **Cancel** button and offers to try again if the model fails. Your samples are saved either way.

![Writing library: the style profile written from two samples, and the samples below it](docs/screenshots/writing.png)

When you ask for help writing a paper, the model loads the `write-in-my-style` skill, which carries your profile, and writes in your voice; type `/write-in-my-style` to force it. Only the profile goes into the chat, never the samples. Samples and the profile are stored in `DATA_DIR/writing/` (set `WRITING_DIR` to move them).

### Daystreak and AI data boundaries

In **To-do → Daystreak**, add a past event and its date to see how many calendar days have passed. Today counts as zero. Counters can be edited, searched, and deleted; counts refresh after local midnight. Daystreaks are stored separately in `DATA_DIR/daystreaks.json` and are never sent to AI or included in the weekly briefing. They do not create calendar events.

![Daystreak cards in the dark theme, each counting the days since a past event](docs/screenshots/daystreak.png)

[AI_DATA_POLICY.md](AI_DATA_POLICY.md) documents which features send which data to the configured models. [CODEX.md](CODEX.md), [CLAUDE.md](CLAUDE.md), and [AGENTS.md](AGENTS.md) reference the same rules. Verify with `python test_daystreaks.py` and `node test_daystreaks.js`.

In the To-do weekly briefing, **Regenerate summary** asks AI to review current active tasks immediately and saves the new briefing for the rest of the week. Automatic refresh stays weekly on Monday. The previous summary remains available if generation fails. Daystreak data stays excluded.

### Continue with another AI

If a reply needs a better answer, use **Continue with another AI** beneath the latest response or the summary icon in the chat composer. Optionally describe what should improve, then choose **Generate prompt**. The configured model produces an editable handoff with the conversation summary, unresolved question, and requirements for a stronger answer. Explanations appear separately under **Notes (not copied)**. **Copy prompt** at the top right copies only the editable prompt, excluding introductory text and notes. Copy it, then open Claude, ChatGPT, Gemini, or Grok using the four links below. Links do not transmit your chat; paste the prompt yourself.

![Continue with another AI: the generated, editable prompt, a Copy prompt button, and links to Claude, ChatGPT, Gemini and Grok](docs/screenshots/handoff.png)

Handoff generation uses only the selected chat and limited source excerpts already saved in it. It excludes hidden reasoning, tool instructions, raw attachments, and other application stores (including Daystreaks). Files and images must be re-uploaded separately if needed. The chat is not modified. Run `python test_handoff.py` to check these boundaries.
