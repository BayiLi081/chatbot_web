# PAI AI data boundaries

This is the shared policy for application changes by Codex, Claude, and other coding agents. Keep this document and the implementation consistent. These rules describe data sent by this application to its configured models, not the coding assistant's own service.

## Local-only data and operations

- **Daystreak is strictly local-only.** Its titles, past dates, IDs, elapsed-day counts, and records must never be included in model prompts, embeddings, weekly briefings, graph extraction, automatic context, or AI tools. Store it separately in `DATA_DIR/daystreaks.json`; never merge it into `todos.json`, calendar events, chat history, or project documents. Creating, reading, editing, deleting, searching, and counting Daystreaks must not call AI. Calculate elapsed civil days in the browser using the user's local date, with today equal to zero days.
- **Notes stay local unless the user asks.** Pages in **Notes** (title, Markdown text, project and section) are stored in `DATA_DIR/notes.json`. Only an explicit **Ask project**, **Ask section** or **Ask page** sends notes to the model (see the table below). Otherwise notes must never be included in model prompts, embeddings, weekly briefings, summaries, graph extraction, project retrieval, automatic context, or AI tools, and the server never reads `notes.json` to build a model request. Creating, editing, moving, searching, and deleting notes must not call AI. Suggesting existing to-do and PDF project names when filing a page reads those stores in the browser only.
- Ordinary task CRUD, completion, tags, checklists, scheduling, filtering, and task-to-calendar markers do not invoke AI. They are stored locally; eligible task data can separately enter the weekly briefing described below.
- Calendar CRUD, Gregorian/lunar date conversion, recurrence expansion, and calendar rendering do not invoke AI. Saved calendar events are not automatically sent to AI, and calendar access must not silently add them to weekly task briefings.
- Viewing chats, Library attachments, projects, installed skills, cached summaries, and existing graphs is local data access, not a reason to run AI. Do not scan the entire data directory to assemble model context.
- Do not put secrets from `.env`, credentials, or unrelated local files into prompts.

## Data allowed for existing AI features

| Feature / trigger | Data sent to the configured model |
| --- | --- |
| Chat Send | Submitted message, relevant conversation context (or its latest compacted context), attached images, attached text-file names and content; relevant system/skill/tool instructions. Project chats can also send retrieved document passages, names, page citations, tool results, paper overviews, and graph results from the associated project. |
| Chat title generation | Recent user message text needed to suggest a title. |
| Chat **Continue with another AI → Generate prompt** | Only the selected chat’s visible user/assistant messages or compacted context, initial objective, latest question and answer, optional improvement request, attachment names/image counts, and limited source excerpts already saved with that chat. Inputs are shortened to a bounded context. Exclude hidden reasoning, tool instructions, raw attachment contents, and all other app stores. Generation uses the configured model. The editable result stays in the browser; generated commentary is separated into notes, and Copy writes only the editable prompt (excluding notes) to the clipboard, and service links open without sending prompt text. Sharing with an external AI happens only when the user pastes/submits it there. |
| Compact chat | The chosen chat context, attached text where included, and the optional user-supplied focus. A chat too long for the model's context window is summarised in parts first (same data, several calls), then the part summaries are merged. |
| Category summary | Messages and attachment text from the selected category, chats, and time scope. |
| Project upload / document processing | Extracted text passages for embeddings; document text for suggested file names and paper overviews. Learning-hub topic checks can embed paper/topic text. |
| Project themes / topic grouping / graph build | Relevant project paper text, overviews, keywords, names, and concepts needed for the requested analysis. Graph extraction uses the configured Ollama backend. |
| Calendar **Fill with AI** | Only the event description submitted for drafting, the browser's current time, and the draft instructions/schema. Existing saved events and tasks are not automatically included. Drafting fills the form; saving is a separate user action. |
| Writing library: add or remove samples, **Update style profile** | The text of the user's own uploaded writing samples (each sample's opening share, at most ~60,000 bytes in all, less when the model's context window is smaller) with their file names, plus the `writing-style-profile` skill instructions. The resulting style profile is stored locally in `WRITING_DIR/library.json`. Viewing the library does not call AI. |
| Chat with the `write-in-my-style` skill loaded | The stored style profile, inserted into that skill's instructions when the model (or a `/write-in-my-style` command) loads it. Never the samples themselves, and nothing from the library in chats that don't load the skill. |
| Notes **Ask project**, **Ask section** or **Ask page** | Only the pages of the chosen project, section or single page (pages under *To be classified* only one at a time): each page's title, project and section names, last-edited date and Markdown text, put together in the browser as one text file attached to a new chat. Nothing is sent until the user sends a question, and the attachment can be removed first. From then on it is sent and saved like any chat attachment (see Chat Send) and appears in the Library. Never other notes or other stores. |
| To-do weekly briefing (automatic weekly review or explicit **Regenerate summary**) | Only active, non-trashed ordinary tasks from `todos.json`: title, list status, start date, deadline, project, area, tags, up to 1,000 characters of notes, and up to 20 checklist items per task. Include at most 150 tasks, prioritizing dated tasks, plus the local date, seven-day date range, and counts. Never include Daystreak records or saved calendar events. Inputs are budgeted by the context window (`OLLAMA_CONTEXT_LENGTH`, minus room for the reply), not by task count: a list too large for one call is shortlisted part by part from the same fields, and only the shortlists go into the final briefing call. |

Model requests go to the configured `OLLAMA_URL` / graph backend, which may point to another workstation. Local storage does not mean that AI-eligible content stays on the browser's computer. Embeddings also count as sending data to AI.

## Weekly summary consistency

- Generate on the first To-do visit of each local Monday-based week; reuse the persisted snapshot until the next week unless the user explicitly clicks **Regenerate summary**. Manual regeneration reads current eligible tasks and replaces the snapshot only after success; the next automatic refresh remains Monday.
- Task edits, task completion, calendar changes, Daystreak changes, list navigation, and page reloads must not invalidate a successful weekly snapshot.
- If the model fails or returns an empty result, preserve any previous successful snapshot and show the failure; allow retry. No active tasks means a deterministic local empty-state summary without an AI call.
- Show the briefing's date range and next refresh date. Do not initiate a briefing request simply to view or edit Daystreaks.

## Requirements when changing AI boundaries

Use explicit fields and narrowly scoped stores when assembling model payloads. Never serialize arbitrary application state or the whole `DATA_DIR`. Do not add a new AI data flow, especially a Daystreak flow, without an explicit user request that changes this policy. Keep AI actions identifiable in the UI. Update this policy and add boundary tests whenever an authorized change affects model inputs.

Validate with `python test_daystreaks.py`, `node test_daystreaks.js`, `python test_notes.py`, `node test_notes.js`, and the existing task/calendar tests. Boundary tests must inspect model inputs and prove that Daystreak operations do not call chat, embedding, or graph model routes.
