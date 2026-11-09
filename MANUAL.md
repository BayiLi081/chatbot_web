# PAI (Personal Assistant AI): User Manual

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

Then set `OLLAMA_CONTEXT_LENGTH` in `.env` to the same number of tokens (default 32768). The app does not change the server's context window; it only uses this number to decide when to turn on the compact button ([Compacting a long chat](#compacting-a-long-chat)).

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

The **sidebar** on the left holds **✎ New chat**, **📁 Projects**, **📚 Learning hubs**, **🧩 Skills** and **Places**, with the chat list below them. **Library** is a secondary action inside **Learning hubs**. Projects, hubs and skills pop out beside their row; click an item to open it, or click elsewhere (or press Esc) to close. The chat list holds only standalone chats. The **◫** icon at the top collapses the sidebar to a narrow row of icons; on a phone-width screen the open sidebar floats over the page.

**Places** lets you save shared pins independently of trips. Click the map or use **Add place by coordinates**, then record a name, visit date, activities and impression. Select a saved place to edit or delete it. Below the map, plan multi-city trips, daily activities, transport and accommodation, and open a print preview. Pins and trips are stored locally in `DATA_DIR/travel.sqlite3`. Location searches go to OpenStreetMap Nominatim and map tiles to Esri; pin notes are not sent to these providers or AI. Only clicking **Inspire Me** sends that city's name to the configured Ollama model for suggestions.

A new chat starts with the message box in the middle of the screen; it moves to the bottom once you send the first message.

| Action | How |
|---|---|
| Send | Type, then **Enter** (or the ↑ button) |
| New line | **Shift+Enter** |
| Stop an answer | The ■ button (the send button while answering). The partial answer is kept. |
| Start a new chat | **✎ New chat** in the sidebar |
| Open an old chat | Click it in the chat list on the left |
| Delete a chat | Hover it in the chat list, then **✕** (asks first) |
| Collapse or expand the sidebar | The **◫** icon at its top (remembered in this browser) |

- **Answers stream in** as they are written and are formatted (headings, lists, tables, code blocks). Links in answers open in a new tab.
- **Thinking:** the model reasons before answering. Click **Thinking** above an answer to read its reasoning. The default thinking level is `max`, so a hard question can take a few minutes, especially the first one after the model loads.
- **Memory:** each message includes the whole conversation so far, so the model remembers earlier messages in the **same** chat. Different chats don't share memory.
- **Chat titles** name the topics of the discussion. After every answer, the model rewrites the title from all your questions so far, so it follows the chat as it moves on. Until the first answer arrives, or if the model can't be reached, the title is your first message. Summary chats keep their *📝 … summary* titles.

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

Every chat belongs to one category: **Work**, **Research**, **Life** or **Miscellaneous** (the default). The chat list groups chats under these headings.

- **New chat:** pick the category in the **Category** menu at the top right *before* sending the first message. **New chat** keeps the category you were last in, so starting from a Work chat gives another Work chat.
- **Existing chat:** change the menu and the chat moves straight away. The menu is locked while that chat is answering.
- Chats created before categories existed are in **Miscellaneous**.

---

## 7. Summaries of work and research chats

The **Work** and **Research** headings in the chat list have a **📝 Summary** button.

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

1. In the sidebar, click **📁 Projects**, then **+ New**, and enter a name.
2. On the project page, click **⬆ Upload papers** and pick one or more files: PDF, TXT, Markdown, HTML or EPUB. Non-PDF files are converted to PDF, so they open and are cited by page like the rest (HTML loses its images and links). A project holds **at most 50 PDFs**. The *Documents (12 of 50)* heading shows how many it has.
3. Wait for *"Extracting text and indexing 2 of 5: …"* to finish. Each PDF is:
   - **Extracted:** its text is read page by page.
   - **Split** into overlapping passages of about 200 words. A passage never spans two pages, so every citation points to one page.
   - **Indexed** for keyword search, and embedded on the workstation for search by meaning.
   - **Renamed** by the chat model from its first pages, e.g. `scan0042.pdf` becomes `Lee 2024 - GPS pings in Jakarta.pdf`. Hover over the name to see the uploaded file name. If the chat model can't be reached, the uploaded name is kept.
   - **Overviewed**, if it is an academic paper: the `paper-overview` skill has the chat model write a structured overview with the title, publication date, year (four digits only), keywords, three **paper-type tags**, the abstract word for word, one paragraph on the method, bullet points from the conclusions, and the limitations and future work the authors themselves state, each with its page. The tags answer three questions, each with one or more values from a fixed list: *contribution type* (what is new: empirical finding, method, theory/conceptual framework, artifact, dataset/benchmark, review/synthesis, position/opinion), *research design* (how the claims are supported: experiment, quasi-experiment, observational, survey, case study, comparative, simulation, benchmark evaluation, formal analysis, qualitative, mixed methods) and *article type* (research article, review, short communication, perspective/viewpoint, technical note, data paper, software paper, replication). Click **📋 Paper overview** under the PDF to read it. **⬇ Export paper overviews (JSON)** on the project page downloads all of the project's overviews as one JSON file, one entry per paper with `title`, `published`, `year` (a number, or `null` if not stated), `keywords`, `contribution_type`, `research_design` and `article_type` (lists), `abstract`, `method`, and `conclusions`, `limitations` and `future_work` (lists), plus its file name and pages. `limitations` and `future_work` are empty lists when the authors state none. They and the three tag lists are `null` for overviews written before those fields existed. Other PDFs (slides, manuals, reports) get no overview. To change the format, edit `skills/research/paper-overview/SKILL.md`, or install your own skill named `paper-overview`. When the format gains a field, **Update N old overviews** on the project page rewrites the overviews written before: the chat model rereads each paper, which takes a minute or more per paper. If it fails for a paper, that paper keeps its old overview.

The document list shows pages and passages for each PDF, plus warnings:
- *"keyword search only"*: the embedding model wasn't reachable. Install the configured embedding model on the Ollama server, then remove and re-upload that PDF.
- *"No text found… scanned PDF"*: the PDF is a scanned image with no text layer. OCR isn't supported, so run it through an OCR tool first (e.g. Adobe Acrobat's "Recognize text") and upload the result.

Click a PDF's name to open it, and **✕** to remove it from the project.

### 8.2 Ask questions

1. On the project page, click **New chat in project**. The chat header shows **📁 project name**.
2. Ask your question. For every question, the app:
   1. **Retrieves evidence:** it ranks all passages by keyword match (BM25) and by meaning (embeddings), merges the two rankings, and keeps the **top 8**.
   2. **Generates a grounded answer:** the model is told to answer **only** from those passages. If they don't hold what it needs, it can **search for more** itself, with its own query, within one paper, or by reading a page an overview cites. It sets aside the passages that turned out useless, so they stop taking up its context. Each search shows a **Searched passages: …** chip. If the answer still isn't there, it says so.
   3. **Links citations:** every claim is followed by `[1]`, `[2]`… Each number is a link that opens that PDF **at the cited page** in a new tab.
3. Under the answer, **Sources** lists the retrieved passages (document, page, opening lines), including any the model searched for. Passages it set aside are dimmed. Click to expand.

To ask about specific PDFs only, click **📑 All PDFs** next to **+** in the message box and tick them. They appear as *📑 Only …* chips above your message, and each sent question shows the PDFs it searched. They stay picked for follow-up questions until you click a chip's **✕**, untick them, or open another chat.

A citation number with no matching passage (the model made it up) stays plain, unlinked text. Treat that claim with suspicion.

Project chats are listed under their project in the sidebar's **📁 Projects** (and **📚 Learning hubs**), not in the chat list. They also have a category, and are included in Work/Research summaries if they're in those categories.

### 8.3 Tips for good answers

- **Make every question self-contained.** Evidence is retrieved for the current question only, so write *"What sample size did the Jakarta GPS study use?"* rather than *"and its sample size?"*.
- **Use the papers' own terms** (dataset names, acronyms, method names). Keyword search finds them reliably.
- **Check the citations.** Click through to the page before quoting anything in your own writing.
- Each answer only sees the evidence for **its** question, and older questions' passages are not re-sent. This keeps the model focused and within its context window.

### 8.4 Knowledge graph (graphify)

Passage search finds text that matches your question. A **knowledge graph** also shows how concepts, methods, datasets and findings **connect across PDFs**. It is built with [graphify](https://pypi.org/project/graphifyy/), installed by `requirements.txt`.

1. On the project page, under **Knowledge graph**, click **🕸 Build knowledge graph**. Your chat model reads every PDF and extracts the concepts and how they relate. This takes a few minutes per PDF. You can leave the page while it runs.
2. Click **🕸 Open graph** to explore it in your browser. Nodes are concepts, lines are relations, and colours are clusters of related concepts.
3. In the project's chats, the model can now **search the graph** when a question is about relations, comparisons or connections, e.g. *"How do these papers measure perceived safety?"*. A **🕸 Searched graph: …** chip shows each lookup. Graph facts are cited by PDF name and page.

The graph does **not** update by itself. After adding or removing PDFs, click **🕸 Rebuild knowledge graph**. PDFs it has already read are reused, so only new ones take time.

This graph maps everything the model finds in the full text. A learning hub also has a much smaller **topic graph** of its sub-themes, papers and shared topics ([section 8.5](#85-learning-hubs-collections-for-a-literature-review)). Chats search only this full graph.

### 8.5 Learning hubs: collections for a literature review

A **learning hub** is a project for the papers of one literature review. It works like a project (chats with page citations, paper overviews, JSON export, knowledge graph), and adds a **topic check**: each new paper is compared with the papers already in the hub, so off-topic papers stand out before they muddy the review.

1. In the sidebar, click **📚 Learning hubs**, then **+ New**, and name the hub after the review topic. Hubs are marked **📚**.
2. Upload papers as in [section 8.1](#81-create-a-project-and-add-pdfs), or click **Add from Library** to choose standalone Library PDFs or papers in another project/hub. Filter by collection (including subcollections), or search by title, author or filename. New Library PDFs run normal AI document processing for passages, naming, overviews and topic checks; processed project papers reuse their existing overview and passages and only run the destination topic check. The same goes for any PDF, uploaded or from Library, whose exact bytes were already processed in another project: it shows *Already indexed in another project: reusing it…* and costs only the topic check. Such papers are stored once on disk (hard links), so a paper in five hubs takes the space of one; deleting it from one hub leaves the others. If the earlier copy failed to embed or get an overview, the PDF is processed again. Originals stay in Library, and Library organization metadata is never sent to AI. PDFs already imported from Library, and processed papers whose names are already in the hub, are greyed out. (The button is on plain project pages too.) After its overview is written, each paper's title, keywords, abstract and method (or its opening text, if it has no overview) are embedded and compared with every earlier paper in the hub.
3. Under each paper, **🧭** shows the result, e.g. *🧭 On topic · fit 0.75 (this hub's papers typically 0.72) · closest: Lu 2019 … (0.68), Tan 2023 … (0.66)*:
   - **Fit** is the paper's similarity to the centre of the hub's earlier papers. **Typical** is how well those papers fit each other, so the verdict adapts to how broad the hub is.
   - **On topic:** fit is at least 80% of typical. **Borderline:** 55–80%, usually a neighbouring field. **Off topic:** below 55%.
   - **Closest** names the three most similar earlier papers.
4. After an upload batch, papers judged **off topic** are listed, and you can remove them in one click or keep them.

**Converting a project:** on a project's page, click **📚 Convert to learning hub**. Every paper is then compared with **all the other papers** (not only earlier ones), so even the first gets a verdict, and you're offered to remove the off-topic ones. Its chats, overviews and knowledge graph stay as they are, and new uploads get the topic check. There is no way back to a plain project. Off-topic papers also lower the *typical* fit the others were judged against, and verdicts aren't recalculated after you remove papers.

In a hub created from scratch, the first paper sets the topic, so it has no 🧭 line. The second only shows similarity, because a single earlier paper gives no baseline. Verdicts start with the third. Each paper is checked once, against the papers present when it was uploaded. The thresholds were tuned on `qwen3-embedding`. With another embedding model, treat borderline results with care.

**Sub-themes:** on a hub's page, click **Find sub-themes** (it needs at least four papers with text). The papers are grouped by the same title, keywords, abstract and method text the topic check uses. The app picks the number of groups (two to eight) that separates the papers best, and the chat model names each group and says in one sentence what its papers share. Treat the groups as a first outline for the review's sections. The same step has the chat model map every paper's keywords onto shared topics, so that e.g. *Mobile phone signalling data* and *mobile phone users* both become *Mobile phone data*. It takes a minute or two in all. Papers uploaded afterwards aren't in any group until you click **Refresh sub-themes**; hovering over the button shows how many are waiting. Removed papers simply drop out of their group.

**Topic graph:** after finding sub-themes, click **🕸 Open topic graph**. Unlike the full knowledge graph ([section 8.4](#84-knowledge-graph-graphify)), it maps only the hub's structure: the hub, its sub-themes, their papers, and the topics that two or more papers share. A topic only one paper has connects nothing, so it is left out; it is still in that paper's overview. Colours are sub-themes. Topics shared across sub-themes get their own colour, *Topics across sub-themes*, because they are what links the review's sections. The page opens instantly and uses the same viewer as the full graph (search, click a node, filter by colour). The model's topic names can differ a little each time you refresh.

**Review skills:** three included skills work across the whole hub rather than only the passages retrieved for a question:

| Type in a hub chat | You get |
|---|---|
| `/research-gaps` | What the hub covers per sub-theme, then three to six gaps, each with the papers behind it and a study that would close it |
| `/conflicting-findings` | Where the papers agree, a table per question they disagree on, and what might explain the difference |
| `/related-work-draft` | A related-work section with one subsection per sub-theme and a citation for every claim. Add your own study or angle after the command to frame it |

These skills first read every paper's overview (shown as **Read all paper overviews** in the answer), grouped by sub-theme if you've found them, so find sub-themes first. Ticked papers ([section 8.2](#82-ask-questions)) limit this to them. `/research-gaps` then reads the page behind each gap it reports (the page the limitation or future-work bullet cites), so those gaps cite the paper's own words by passage number. Other citations name the paper, e.g. *(Lu 2019 - Street view perception, p. 3)*; replace them with your formatted references. Overviews don't record authors, and gaps are only gaps in this hub, not in the literature. A broad question such as "what do these papers disagree on?" can trigger the same step without a command.

### 8.6 Deleting a project

**Delete project** on the project page removes the project and its PDFs. **Its chats are kept** and move to their categories. Citation links in those chats stop working, because the PDFs are gone.

---

## 9. Skills

A skill is a set of instructions for a particular kind of task (e.g. how to summarise a paper). Installed skills are listed under **🧩 Skills** in the sidebar. Seven are included: `paper-summary`; `paper-overview`, which also runs by itself on every PDF uploaded to a project ([section 8.1](#81-create-a-project-and-add-pdfs)); the review skills `research-gaps`, `conflicting-findings` and `related-work-draft`, for project and hub chats ([section 8.5](#85-learning-hubs-collections-for-a-literature-review)); and the Writing library's `writing-style-profile`, which runs by itself, and `write-in-my-style`. [`skills/CATALOG.md`](skills/CATALOG.md) lists them all with what each does and when it is loaded.

Skills are grouped by folder: the included skills are in `skills/research/` and `skills/writing/` and are listed under **Research** and **Writing** in the panel. To start another group, add a folder such as `skills/writing/<skill-name>/SKILL.md`. It appears under its own heading, with no code change. The group is not part of a skill's name, so `/research-gaps` stays `/research-gaps`. Skills installed through the app are listed under **Other**, except one that replaces an included skill, which stays in that skill's group.

### 9.1 Using skills

- **Automatically:** with every message the model gets a skill catalog: a table per group giving each skill's name, its triggers ("Load it when") and its description. When your message matches one or more skills, it loads their instructions and follows them. The answer shows **📘 Using skill: name**. Skills whose triggers are `automatic` run on uploads only and are left out of the catalog. Hover a skill under **🧩 Skills** to see its triggers.
- **On purpose:** start your message with `/skill-name`, e.g. `/paper-summary` plus a screenshot of a paper. Clicking a skill under **🧩 Skills** types this for you.

### 9.2 Installing, updating and removing

- **Install:** click **+ Install** next to Skills and pick a `SKILL.md` file. If a skill with the same name exists, you'll be asked whether to replace it.
- **Uninstall a personal skill:** hover it, then **✕**. This deletes its user-data folder. Bundled examples are read-only in the app and do not show an uninstall button.
- **Edit a bundled example:** edit `skills/<group>/<name>/SKILL.md` (e.g. `skills/research/research-gaps/SKILL.md`) in a code editor. This changes the shared repository copy.
- **Edit a personal skill:** install it through the app, then edit its `SKILL.md` under your user data directory (see [Where your data lives](#11-where-your-data-lives-backups-and-deleting)). Personal skills override bundled skills with the same name and are not stored in the repository.

### 9.3 Writing a SKILL.md

```markdown
---
name: meeting-notes
description: Turn rough meeting notes into minutes with decisions and actions.
triggers: write up the meeting; meeting minutes; action items from these notes; 会议纪要
---
Write the minutes with these headings: Attendees, Decisions, Action items (owner + due date), Open questions.
Keep each bullet to one line. Never invent names or dates that are not in the notes.
```

Rules:
- The file must start with the `---` header block.
- `name`: lowercase letters, digits and hyphens only (it becomes the folder name).
- `description`: one line saying **what** the skill does.
- `triggers` (optional): one line saying **when** to load it: the requests, phrases (in any language) and settings that call for it, separated by semicolons, and which other skill to load with it. The model chooses skills mainly from this line, so make it specific. Without it, the model goes by the description. Write `triggers: automatic` for a skill the app runs by itself, so it is kept out of chats.
- Header values must each fit on one line, and must not start or end with a quotation mark.
- After changing a bundled skill's header, run `python chat.py catalog` to rewrite `skills/CATALOG.md`; `python test_chat.py` fails until you do.
- Below the header, write the instructions the model should follow.

Limits:
- Only `SKILL.md` itself is used. Other files in a skill's folder (references, scripts) are ignored, so Claude Code skills that run commands won't work here.
- The model can load at most 3 skills per answer.

---

## Compacting a long chat

Click the **compact** button next to **+** in the message box, or type `/compact` (optionally followed by what to keep, e.g. `/compact keep the page numbers`). The model summarises the chat so far and from then on sees that summary instead of the earlier messages, which frees up its context window. The earlier messages stay visible above an expandable **Conversation compacted** note. If the model is unreachable, the chat is left unchanged.

The button stays greyed out until the chat nears the model's context window, then turns amber: that is when the app estimates (at about 4 characters a token) that the next question will fill three quarters of `OLLAMA_CONTEXT_LENGTH` ([setup step 2.4](#24-optional-context-size)). Typing `/compact` works at any time.

---

## 10. Library

Open **Learning hubs → Library** to access the Library.

**Library** brings together chat images, text attachments, and project or learning-hub papers in a three-pane organizer inspired by Zotero.

- **Add PDF:** select a collection and click **Add PDF**. Choose a PDF (up to 50 MB) and confirm the destination; **My Library (unfiled)** is also available. The file appears immediately. **Extract paper metadata with AI** is checked by default; turn it off to upload without AI. Extraction runs in the background, sending only bounded text from that PDF’s first five pages to the configured model, and fills missing title, authors, publication year, journal/conference and DOI. Existing details, tags and collection names are never sent. Existing/manual fields are preserved. **AI extraction evidence** lists supporting quotes and PDF page numbers; verify the results before using them as citations. Unsupported fields remain blank. Item details includes **Fill missing metadata with AI** for existing uploads and retries. Failures retain the PDF and current details; scanned PDFs without selectable text need OCR first. Use **Open file** to view it, and **Delete PDF…** in item details to remove the original and its memberships permanently. Deleting a collection alone keeps its PDFs. Back up `DATA_DIR/library_files/`, `DATA_DIR/library_files.json` and `DATA_DIR/library.json` together.
- **Collections:** click **New collection** and choose its parent to create a folder or subfolder. **Edit / move collection** renames it or changes its parent. Items can belong to multiple collections without duplicating their source files. Selecting a collection shows its direct members; turn on **Include subcollections** to include descendants.
- **File items:** select their checkboxes, choose a destination and click **Add to collection**, or drag selected rows onto a collection. **Remove from collection** removes only membership in the selected collection. Deleting a collection also removes its subcollections, but keeps every file and memberships in other collections.
- **Tags and reading lists:** add tags in bulk or edit an item's comma-separated tags. Click tags on the left to filter; selecting several requires all selected tags. **Starred** shows favorites and **Unfiled Items** shows items without any collection.
- **Search and sort:** search title, original file name, source, author, year, publication, DOI, tags and local notes. Search combines with the current collection, type and tag filters. Sort by title, year, source or type. **Reset filters** clears search, type and tag filters within the current collection.
- **Item details:** click an item title to edit its display title, author(s), year, publication, DOI, tags, notes and collection memberships, then **Save details**. These are manually entered fields; editing them does not rename or change the original file, project index or model context. Images also show a preview. **Open file** and **Open source chat** / **Open project / hub** navigate to the originals.
- **Permanent deletion:** **Delete attachment from chat…** in item details removes a chat attachment from all collections and future chat context. It cannot be undone. An answering chat must stop or finish first. Delete project papers from their project's page.

Add new Library items by attaching images/text files in a chat or uploading papers to a project. Collections, tags and item details persist locally in `DATA_DIR/library.json`; back up that file together with the original chats and projects. Browsing, searching, organizing and editing Library details never calls AI. This organizer does not implement Zotero sync, browser capture or citation generation.

---

## 11. Where your data lives, backups and deleting

| What | Default location |
|---|---|
| Library collections, tags and local item details | `~/.local/share/ollama_web/library.json` |
| Places and travel itineraries | `~/.local/share/ollama_web/travel.sqlite3` |
| Chats and attachments | `~/.local/share/ollama_web/chats/` |
| Projects, PDFs, extracted passages and search indexes | `~/.local/share/ollama_web/projects/` |
| Personal skills installed through the app | `~/.local/share/ollama_web/skills/` |
| Bundled example skills | `skills/` in the repository, one folder per group (e.g. `skills/research/`) |

Everything you submit (messages, images, text files, uploaded papers, installed skills) and everything made from it (overviews, search indexes, knowledge graphs, summaries) is saved in this one data directory on the computer running the app. Set `DATA_DIR` in `.env` to move all of it, or `CHAT_DIR`, `PROJECT_DIR`, or `SKILLS_DIR` to move one part. On Windows, check the actual home directory and paths for the Python environment you use. Under WSL, `~/.local/share` is on the WSL disk, which OneDrive does not sync.

- **Keep it out of synced folders:** OneDrive, Dropbox, iCloud and similar upload whatever is in their folders to the cloud. The repository folder may be one of them, so the data directory is deliberately outside it. If a data folder is inside OneDrive, the app prints a warning when it starts.
- **Sharing:** the data directory is outside the repository, so normal Git commits do not include it. `.gitignore` also excludes `data/`, `chats/`, `projects/`, PDFs and backups in case a setting ever points inside the repository.
- **Knowledge graphs:** graphify runs inside each project's folder, and the app turns off graphify's optional question log (which would otherwise go to `~/.cache`).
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
| `OLLAMA_CONTEXT_LENGTH` | `32768` | The Ollama server's context window in tokens; set it to match the server. Only decides when the compact button turns on. |
| `DATA_DIR` | `~/.local/share/ollama_web` | Where everything you submit is saved (chats, projects, installed skills). Keep it out of OneDrive and other synced folders. |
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
| `Could not read x.pdf (…)` | Damaged or password-protected file | Re-save or unlock the file and upload again |
| `Upload a PDF, TXT, Markdown, HTML or EPUB file.` | Other formats (e.g. Word) aren't supported | Save or print it as PDF first |
| A paper in a learning hub shows *"No topic check: embedding failed"* | The embedding model wasn't reachable during upload | Check the tunnel, then remove and re-upload the paper |
| The model forgets the start of a long chat, ignores an attached file, or a summary misses older chats | The prompt is longer than the model's context window | Increase the context size on the Ollama server ([setup step 2.4](#24-optional-context-size)), start a new chat, or summarise a smaller range |
| Answers show raw `**markdown**` or the page looks broken | The laptop can't reach the CDN for the formatting libraries | Check the internet connection and reload |
| `Error: That port is already in use.` when starting | Something else uses port 8000 (maybe the app is already running) | Use the open app, or run `chat.py runserver 8001` |
| A citation opens the PDF at page 1, not the cited page | The PDF viewer ignores `#page=` | Use Chrome or Edge's built-in viewer, or use the page number shown in Sources |
| A citation link gives `{"error": "not found"}` | The PDF or project was deleted | Re-upload the PDF (the old answer keeps its text in Sources) |
| PDF shows *"No paper overview: the chat model failed…"* | The chat model wasn't reachable during upload | Check the tunnel, then remove and re-upload the PDF |
| `Building the knowledge graph failed: … No module named graphify` | graphify isn't installed in the app's Python | Run `python -m pip install -r requirements.txt` in the app's virtual environment, then restart |
| `Building the knowledge graph failed: … all semantic chunks failed` | The chat model couldn't be reached or returned no usable result | Check the tunnel and `OLLAMA_MODEL`, then click **Rebuild knowledge graph** |
| **🕸 Open graph** shows a blank page | The page loads its drawing library from the internet (unpkg.com) | Check the internet connection and reload |

---

## 14. Known limits

- **Single user, local only:** no login, and not meant to be opened from other devices.
- **One answer per chat at a time.** Different chats can answer in parallel, but the workstation may be slower.
- **Projects:**
  - Scanned PDFs need OCR first.
  - Figures and tables are only seen as whatever text they contain.
  - Retrieval uses the current question only.
  - At most 50 PDFs per project. Very long documents count as one PDF but slow things down like many: every passage is re-read per question, and the knowledge graph takes longer to build.
  - The review skills read every overview at once, about 400 words per paper. At 50 papers that is about 27,000 tokens, which nearly fills a 32k context window ([section 2.4](#24-optional-context-size)). In a large hub, tick the papers of a few sub-themes ([section 8.2](#82-ask-questions)) or raise the context size.
  - The model keeps at most 24 passages at once, and gets 6 rounds of tool calls (searches, overviews, skills) per answer. Each search round sends the whole context to the model again, so answers that search a lot take noticeably longer.
- **Summaries** send all selected history in one prompt (see the size limit in [section 7](#7-summaries-of-work-and-research-chats)).
- **Skills:** only `SKILL.md` is used, with one-line header values.
- **Not available:** regenerate or edit a message, copy buttons, code colouring, maths (LaTeX) rendering, a model picker, and shrinking large photos before upload.
