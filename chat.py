"""Single-file Django ChatGPT-style app backed by the workstation's Ollama.

Setup: cp .env.example .env   then edit .env for your machine (real environment variables override it).
Run:  python chat.py runserver   then open http://127.0.0.1:8000
Needs Ollama at OLLAMA_URL, e.g. an SSH tunnel: laptop 127.0.0.1:11435 -> workstation 127.0.0.1:11434.
"""
import base64
import json
import math
import os
import re
import shutil
import sys
import threading
import time
import urllib.error
import urllib.request
import uuid
from collections import Counter
from datetime import datetime
from pathlib import Path

import numpy as np
import pymupdf
from django.conf import settings
from django.http import FileResponse, HttpResponse, JsonResponse, StreamingHttpResponse
from django.middleware.csrf import get_token
from django.urls import path
from django.views.decorators.http import require_http_methods

HERE = Path(__file__).resolve().parent


def load_env(f):
    # real environment variables win, so `OLLAMA_MODEL=x python chat.py runserver` still overrides .env
    if f.is_file():
        for line in f.read_text(encoding="utf-8-sig").splitlines():  # -sig: Windows Notepad may add a BOM
            key, sep, value = line.partition("=")
            value = value.split(" #")[0].strip().strip("\"'")
            if sep and value and not key.lstrip().startswith("#"):  # blank value = keep the default
                os.environ.setdefault(key.strip(), value)


load_env(HERE / ".env")
OLLAMA = os.environ.get("OLLAMA_URL", "http://127.0.0.1:11435")
MODEL = os.environ.get("OLLAMA_MODEL", "qwen3:latest")
# API accepts true/false/"low"/"medium"/"high"/"max" (not the CLI's "xhigh")
THINK = os.environ.get("OLLAMA_THINK", "max")
THINK = {"true": True, "false": False}.get(THINK, THINK)
USER_DATA = Path.home() / ".local/share/ollama_web"
CHATS = Path(os.environ.get("CHAT_DIR", USER_DATA / "chats"))
CHATS.mkdir(parents=True, exist_ok=True)
SEND_LOCKS = {}
BUNDLED_SKILLS_DIR = Path(os.environ.get("BUNDLED_SKILLS_DIR", HERE / "skills"))
SKILLS_DIR = Path(os.environ.get("SKILLS_DIR", USER_DATA / "skills"))
MAX_SKILL_LOADS = 3  # stops a model that keeps calling load_skill from looping forever
SKILL_PROMPT = """You have skills: folders of specialised instructions.
Before answering, if the user's request matches a skill's description, call load_skill with that skill's name,
then follow the instructions it returns. Do not load a skill that does not clearly match.

Available skills:
"""
PROJECTS = Path(os.environ.get("PROJECT_DIR", USER_DATA / "projects"))
PROJECTS.mkdir(parents=True, exist_ok=True)
PROJECT_LOCK = threading.Lock()  # guards project.json read-modify-write
EMBED_MODEL = os.environ.get("OLLAMA_EMBED_MODEL", "nomic-embed-text")
CHUNK_WORDS, CHUNK_OVERLAP, TOP_K = 200, 40, 8
GROUNDED_PROMPT = """Answer the question using only the evidence passages below, which come from the user's project documents.
After every claim, cite the passage(s) it comes from by number in square brackets, like [2] or [1][3].
If the passages do not contain the answer, say so plainly instead of guessing.

<evidence>
{evidence}
</evidence>

Question: {question}"""
CATEGORIES = ("work", "research", "life", "misc")
SUMMARY_PROMPTS = {
    "work": "Summarise my work chats in the attached history: main topics, decisions made, "
            "action items and open questions. Group by topic and give dates.",
    "research": "Summarise my research chats in the attached history: research questions, methods and ideas discussed, "
                "findings, papers or sources mentioned, and open questions / next steps. Group by topic and give dates.",
}

settings.configure(
    DEBUG=False,
    SECRET_KEY="local-only",
    ALLOWED_HOSTS=["localhost", "127.0.0.1", "::1"],
    ROOT_URLCONF=__name__,
    MIDDLEWARE=["django.middleware.csrf.CsrfViewMiddleware"],
    DATA_UPLOAD_MAX_MEMORY_SIZE=50 * 1024 * 1024,  # images arrive base64-encoded in the JSON body
)


def save(f, data):
    tmp = f.with_suffix(".tmp")
    tmp.write_text(json.dumps(data), encoding="utf-8")
    tmp.replace(f)  # atomic, so a crash mid-write never corrupts the chat


def chat_files():
    # shortcut: reads every chat file; fine for hundreds of chats, move to sqlite if the sidebar or library gets slow
    return sorted(CHATS.glob("*.json"), key=lambda f: f.stat().st_mtime, reverse=True)


def while_idle(cid, edit):
    """Run edit() under the chat's send lock; a reply still streaming would otherwise save over the edit."""
    lock = SEND_LOCKS.setdefault(cid, threading.Lock())
    if not lock.acquire(blocking=False):
        return JsonResponse({"error": "This chat is still answering. Stop it or let it finish, then try again."}, status=409)
    try:
        edit()
        return JsonResponse({})
    finally:
        lock.release()


def parse_skill(text):
    """Split a SKILL.md into (frontmatter dict, instructions), or None if it has no --- header."""
    m = re.match(r"---\s*\n(.*?)\n---\s*\n(.*)", text, re.S)
    if not m:
        return None
    # shortcut: only single-line "key: value" frontmatter; add PyYAML if skills use multi-line YAML
    meta = {k.strip(): v.strip().strip("\"'") for k, _, v in (line.partition(":") for line in m[1].splitlines()) if v}
    return meta, m[2].strip()


def load_skills():
    """Read bundled and per-user skills fresh on every request."""
    skills = {}
    roots = dict.fromkeys((BUNDLED_SKILLS_DIR, SKILLS_DIR))
    for root in roots:
        for f in sorted(root.glob("*/SKILL.md")):
            parsed = parse_skill(f.read_text(encoding="utf-8"))
            if parsed:
                meta, body = parsed
                bundled = f.parent.resolve().parent == BUNDLED_SKILLS_DIR.resolve()
                skills[meta.get("name", f.parent.name)] = {
                    "description": meta.get("description", ""), "body": body, "dir": f.parent,
                    "bundled": bundled,
                }
    return skills


def project_dir(pid):
    """The project's folder, or None if pid is not a UUID of an existing project (so it can't escape PROJECTS)."""
    try:
        d = PROJECTS / str(uuid.UUID(str(pid)))
    except ValueError:
        return None
    return d if (d / "project.json").exists() else None


def extract_chunks(pdf_bytes):
    """Return (page count, passages): overlapping ~200-word passages that never cross a page, so citations name one page."""
    chunks = []
    with pymupdf.open(stream=pdf_bytes, filetype="pdf") as doc:
        if doc.needs_pass:
            raise ValueError("the PDF is password-protected")
        for page_no, page in enumerate(doc, 1):
            words = page.get_text().split()
            for i in range(0, max(len(words) - CHUNK_OVERLAP, 1), CHUNK_WORDS - CHUNK_OVERLAP):
                if words[i:i + CHUNK_WORDS]:
                    chunks.append({"page": page_no, "text": " ".join(words[i:i + CHUNK_WORDS])})
        return doc.page_count, chunks


def embed(texts):
    """Unit-length embedding rows from the workstation's embedding model. Raises OSError/ValueError if unavailable."""
    vecs = []
    for i in range(0, len(texts), 32):
        payload = json.dumps({"model": EMBED_MODEL, "input": texts[i:i + 32]}).encode()
        req = urllib.request.Request(f"{OLLAMA}/api/embed", payload, {"Content-Type": "application/json"})
        with urllib.request.urlopen(req, timeout=900) as r:
            vecs += json.load(r)["embeddings"]
    m = np.array(vecs, dtype=np.float32)
    return m / np.maximum(np.linalg.norm(m, axis=1, keepdims=True), 1e-12)


def tokenize(text):
    return re.findall(r"\w+", text.lower())


def bm25(query, docs, k1=1.5, b=0.75):
    """Okapi BM25 score of each tokenised doc for the query tokens."""
    avgdl = sum(map(len, docs)) / len(docs) or 1
    df = Counter(t for d in docs for t in set(d))
    scores = []
    for d in docs:
        tf = Counter(d)
        scores.append(sum(math.log(1 + (len(docs) - df[t] + 0.5) / (df[t] + 0.5))
                          * tf[t] * (k1 + 1) / (tf[t] + k1 * (1 - b + b * len(d) / avgdl))
                          for t in set(query) if t in tf))
    return scores


def retrieve(pdir, question):
    """Top passages for the question: BM25 and embedding rankings merged by reciprocal rank fusion."""
    # shortcut: loads every passage per question; fine for a few thousand pages, move to a vector DB beyond that
    passages, vec_rows, vec_idx = [], [], []
    for doc in json.loads((pdir / "project.json").read_text(encoding="utf-8"))["docs"]:
        chunks = json.loads((pdir / f"{doc['id']}.json").read_text(encoding="utf-8"))
        if (pdir / f"{doc['id']}.npy").exists():
            vec_rows.append(np.load(pdir / f"{doc['id']}.npy"))
            vec_idx += range(len(passages), len(passages) + len(chunks))
        passages += [{"project": pdir.name, "doc": doc["id"], "name": doc["name"], **c} for c in chunks]
    if not passages:
        return []
    scores = bm25(tokenize(question), [tokenize(p["text"]) for p in passages])
    rankings = [[i for i in sorted(range(len(passages)), key=lambda i: -scores[i]) if scores[i] > 0]]
    if vec_idx:
        try:
            sims = np.vstack(vec_rows) @ embed([question])[0]
            rankings.append([vec_idx[i] for i in np.argsort(-sims)])
        except (OSError, ValueError, KeyError):
            pass  # embedding model unavailable or changed size: keyword ranking alone still works
    fused = Counter()
    for ranking in rankings:
        for rank, i in enumerate(ranking):
            fused[i] += 1 / (60 + rank)  # 60 is the usual RRF constant
    return [passages[i] for i, _ in fused.most_common(TOP_K)]


def chat_request(messages, skills, tools):
    # thinking and the "skill" label are display-only; they are not sent back to the model
    history = [{k: m[k] for k in ("role", "content", "images", "tool_calls", "tool_name") if k in m} for m in messages]
    last_question = max((i for i, m in enumerate(messages) if m["role"] == "user"), default=-1)
    for i, (h, m) in enumerate(zip(history, messages)):
        # attached text files are stored apart from the typed text and inlined only for the model
        h["content"] += "".join(f'\n\n<file name="{x["name"]}">\n{x["text"]}\n</file>' for x in m.get("files", []))
        # only the newest question carries its evidence, so old passages don't crowd the context window
        if i == last_question and "evidence" in m:
            evidence = "\n\n".join(f"[{n}] {e['name']}, page {e['page']}:\n{e['text']}" for n, e in enumerate(m["evidence"], 1))
            h["content"] = GROUNDED_PROMPT.format(evidence=evidence or "(no passages matched)", question=h["content"])
    payload = {"model": MODEL, "messages": history, "think": THINK}
    if skills:
        listing = "\n".join(f"- {name}: {s['description']}" for name, s in skills.items())
        payload["messages"] = [{"role": "system", "content": SKILL_PROMPT + listing}] + history
        if tools:
            payload["tools"] = [{"type": "function", "function": {
                "name": "load_skill",
                "description": "Load the full instructions of one skill.",
                "parameters": {"type": "object", "required": ["name"],
                               "properties": {"name": {"type": "string", "enum": list(skills)}}},
            }}]
    return urllib.request.Request(f"{OLLAMA}/api/chat", json.dumps(payload).encode(), {"Content-Type": "application/json"})


@require_http_methods(["GET", "POST"])
def skill_list(request):
    if request.method == "GET":
        return JsonResponse([{"name": n, "description": s["description"], "bundled": s["bundled"]}
                             for n, s in load_skills().items()], safe=False)
    # install: body is {"text": <SKILL.md contents>, "replace": bool}
    body = json.loads(request.body)
    text = str(body.get("text", ""))
    parsed = parse_skill(text)
    # the name becomes a folder name, so allow only Claude-style skill names (no "/" or "..")
    if not parsed or not re.fullmatch(r"[a-z0-9][a-z0-9-]{0,63}", parsed[0].get("name", "")) or not parsed[0].get("description"):
        return JsonResponse({"error": "Not a valid SKILL.md. It needs a --- header with a name "
                                      "(lowercase letters, digits, hyphens) and a description."}, status=400)
    name = parsed[0]["name"]
    skills = load_skills()
    if name in skills and not body.get("replace"):
        return JsonResponse({"error": f"A skill named {name} is already installed.", "exists": True}, status=409)
    folder = SKILLS_DIR / name
    folder.mkdir(parents=True, exist_ok=True)
    (folder / "SKILL.md").write_text(text, encoding="utf-8")
    return JsonResponse({"name": name})


@require_http_methods(["DELETE"])
def skill_detail(request, name):
    skill = load_skills().get(name)
    if not skill:
        return JsonResponse({"error": "not found"}, status=404)
    if skill["bundled"]:
        return JsonResponse({"error": "Built-in skills cannot be uninstalled."}, status=409)
    shutil.rmtree(skill["dir"])  # dir comes from globbing SKILLS_DIR, never from the request
    return JsonResponse({})


def index(request):
    get_token(request)  # sets the csrftoken cookie that the page's fetch() calls send back
    return HttpResponse((HERE / "index.html").read_text(encoding="utf-8"))


def chat_list(request):
    chats = []
    for f in chat_files():
        data = json.loads(f.read_text(encoding="utf-8"))
        chats.append({"id": f.stem, "title": data["title"], "category": data.get("category", "misc"),
                      "summary": data.get("summary", False), "project": data.get("project")})
    return JsonResponse(chats, safe=False)


@require_http_methods(["GET", "POST"])
def project_list(request):
    if request.method == "POST":
        name = str(json.loads(request.body).get("name", "")).strip()[:100]
        if not name:
            return JsonResponse({"error": "A project needs a name."}, status=400)
        pid = str(uuid.uuid4())
        (PROJECTS / pid).mkdir()
        save(PROJECTS / pid / "project.json", {"name": name, "docs": []})
        return JsonResponse({"id": pid})
    projects = []
    for f in PROJECTS.glob("*/project.json"):
        meta = json.loads(f.read_text(encoding="utf-8"))
        projects.append({"id": f.parent.name, "name": meta["name"], "docs": len(meta["docs"])})
    return JsonResponse(sorted(projects, key=lambda p: p["name"].lower()), safe=False)


@require_http_methods(["GET", "DELETE"])
def project_detail(request, pid):
    pdir = project_dir(pid)
    if not pdir:
        return JsonResponse({"error": "not found"}, status=404)
    if request.method == "DELETE":
        shutil.rmtree(pdir)  # its chats are kept; without the project they become ordinary chats
        return JsonResponse({})
    return JsonResponse({"id": pdir.name, **json.loads((pdir / "project.json").read_text(encoding="utf-8"))})


@require_http_methods(["POST"])
def project_upload(request, pid):
    """Extract a PDF's text per page, split it into passages and embed them (keyword-only if embedding fails)."""
    pdir = project_dir(pid)
    upload = request.FILES.get("pdf")
    if not pdir or not upload:
        return JsonResponse({"error": "Send one PDF as the 'pdf' field to an existing project."}, status=400)
    data = upload.read()
    try:
        pages, chunks = extract_chunks(data)
    except (RuntimeError, ValueError) as e:  # pymupdf raises RuntimeError subclasses for broken files
        return JsonResponse({"error": f"Could not read {upload.name} as a PDF ({e})."}, status=400)
    doc_id = str(uuid.uuid4())
    entry = {"id": doc_id, "name": upload.name, "pages": pages, "chunks": len(chunks), "embedded": False}
    if not chunks:
        entry["warning"] = "No text found. This looks like a scanned PDF, and OCR isn't supported yet."
    else:
        try:
            np.save(pdir / f"{doc_id}.npy", embed([c["text"] for c in chunks]))
            entry["embedded"] = True
        except (OSError, ValueError, KeyError) as e:
            entry["warning"] = (f"Keyword search only: embedding failed ({e}). "
                                f"Run `ollama pull {EMBED_MODEL}` on the workstation, then upload this PDF again.")
    (pdir / f"{doc_id}.pdf").write_bytes(data)
    (pdir / f"{doc_id}.json").write_text(json.dumps(chunks), encoding="utf-8")
    with PROJECT_LOCK:
        meta = json.loads((pdir / "project.json").read_text(encoding="utf-8"))
        meta["docs"].append(entry)
        save(pdir / "project.json", meta)
    return JsonResponse(entry)


@require_http_methods(["GET", "DELETE"])
def project_doc(request, pid, doc):
    pdir = project_dir(pid)
    if not pdir or not (pdir / f"{doc}.pdf").exists():
        return JsonResponse({"error": "not found"}, status=404)
    if request.method == "GET":
        # inline, so citation links ending in #page=N open the browser's PDF viewer at that page
        return FileResponse(open(pdir / f"{doc}.pdf", "rb"), content_type="application/pdf")
    with PROJECT_LOCK:
        meta = json.loads((pdir / "project.json").read_text(encoding="utf-8"))
        meta["docs"] = [d for d in meta["docs"] if d["id"] != str(doc)]
        save(pdir / "project.json", meta)
    for suffix in (".pdf", ".json", ".npy"):
        (pdir / f"{doc}{suffix}").unlink(missing_ok=True)
    return JsonResponse({})


@require_http_methods(["GET", "PATCH", "DELETE"])
def chat_detail(request, cid):
    f = CHATS / f"{cid}.json"
    if not f.exists():
        return JsonResponse({"error": "not found"}, status=404)
    if request.method == "DELETE":
        return while_idle(cid, f.unlink)
    if request.method == "PATCH":
        category = json.loads(request.body).get("category")
        if category not in CATEGORIES:
            return JsonResponse({"error": f"category must be one of {CATEGORIES}"}, status=400)

        def recategorise():
            data = json.loads(f.read_text(encoding="utf-8"))
            data["category"] = category
            save(f, data)

        return while_idle(cid, recategorise)
    return HttpResponse(f.read_text(encoding="utf-8"), content_type="application/json")


def library(request):
    """Every image and text file attached in any chat, newest chat first."""
    items = []
    for f in chat_files():
        data = json.loads(f.read_text(encoding="utf-8"))
        for i, m in enumerate(data["messages"]):
            where = {"chat": f.stem, "title": data["title"], "msg": i}
            items += [{**where, "kind": "images", "idx": j} for j in range(len(m.get("images", [])))]
            items += [{**where, "kind": "files", "idx": j, "name": x["name"], "size": len(x["text"])}
                      for j, x in enumerate(m.get("files", []))]
    return JsonResponse(items, safe=False)


@require_http_methods(["GET", "DELETE"])
def attachment(request, cid, msg, kind, idx):
    f = CHATS / f"{cid}.json"
    read = lambda: json.loads(f.read_text(encoding="utf-8"))
    try:
        item = read()["messages"][msg][kind][idx]
    except (FileNotFoundError, IndexError, KeyError):
        return JsonResponse({"error": "not found"}, status=404)
    if request.method == "GET":
        if kind == "images":
            return HttpResponse(base64.b64decode(item), content_type="image/png")  # browsers sniff the real format
        resp = HttpResponse(item["text"], content_type="text/plain; charset=utf-8")
        resp["X-Content-Type-Options"] = "nosniff"  # never render an uploaded .html as a page
        return resp

    def remove():
        data = read()  # re-read under the lock
        items = data["messages"][msg][kind]
        del items[idx]
        if not items:
            del data["messages"][msg][kind]
        save(f, data)

    return while_idle(cid, remove)


def reply_stream(cid, msg, new_chat):
    """Append msg to the chat (created from new_chat if missing) and stream the model's reply as NDJSON."""
    f = CHATS / f"{cid}.json"
    # one send per chat at a time: after Stop, the old request saves its partial reply before the next one reads the file
    with SEND_LOCKS.setdefault(cid, threading.Lock()):
        data = json.loads(f.read_text(encoding="utf-8")) if f.exists() else {**new_chat, "messages": []}
        data["messages"].append(msg)
        save(f, data)  # keep the question even if the model call fails
        if "evidence" in msg:
            yield json.dumps({"evidence": msg["evidence"]}).encode() + b"\n"
        skills = load_skills()
        try:
            forced = re.match(r"/([\w-]+)", msg["content"])
            # "/name ..." forces a skill, recorded as if the model had asked for it
            calls = [{"function": {"name": "load_skill", "arguments": {"name": forced[1]}}}] if forced and forced[1] in skills else []
            if calls:
                data["messages"].append({"role": "assistant", "content": "", "thinking": "", "tool_calls": calls})
            for rounds_left in range(MAX_SKILL_LOADS, -1, -1):
                for call in calls:
                    name = str(call["function"]["arguments"].get("name", ""))
                    instructions = skills[name]["body"] if name in skills else f"No skill named {name!r}."
                    data["messages"].append({"role": "tool", "tool_name": "load_skill", "content": instructions, "skill": name})
                    yield json.dumps({"skill": name}).encode() + b"\n"
                req = chat_request(data["messages"], skills, rounds_left > 0)
                reply = {"role": "assistant", "content": "", "thinking": "", "ts": time.time()}
                data["messages"].append(reply)  # filled in place while streaming
                # timeout is per read; loading a 27B model can take a while
                with urllib.request.urlopen(req, timeout=900) as r:
                    for line in r:
                        m = json.loads(line).get("message", {})
                        reply["content"] += m.get("content", "")
                        reply["thinking"] += m.get("thinking", "")
                        if m.get("tool_calls"):
                            reply.setdefault("tool_calls", []).extend(m["tool_calls"])
                        yield line  # pass Ollama's NDJSON straight through to the browser
                calls = reply.get("tool_calls", [])
                if not calls:
                    break
        except urllib.error.HTTPError as e:
            yield json.dumps({"error": f"Ollama error {e.code}: {e.read().decode()}"}).encode() + b"\n"
        except OSError as e:
            yield json.dumps({"error": f"Cannot reach Ollama at {OLLAMA} ({e}). Is the SSH tunnel open?"}).encode() + b"\n"
        finally:
            # also runs on Stop: the browser disconnecting closes this generator, so partial replies are kept
            data["messages"] = [m for m in data["messages"]
                                if m["role"] != "assistant" or m["content"] or m["thinking"] or m.get("tool_calls")]
            save(f, data)


@require_http_methods(["POST"])
def send(request, cid):
    body = json.loads(request.body)
    msg = {"role": "user", "content": str(body.get("text", "")), "ts": time.time()}
    if body.get("images"):
        msg["images"] = [str(b) for b in body["images"]]
    if body.get("files"):
        msg["files"] = [{"name": str(x["name"]), "text": str(x["text"])} for x in body["files"]]
    title = " ".join(msg["content"].split())[:50] or next((x["name"] for x in msg.get("files", [])), "Image")
    category = body.get("category") if body.get("category") in CATEGORIES else "misc"  # only used for a new chat
    new_chat = {"title": title, "category": category}

    # project chats: retrieve evidence from the project's PDFs before every question
    f = CHATS / f"{cid}.json"
    project = json.loads(f.read_text(encoding="utf-8")).get("project") if f.exists() else body.get("project")
    pdir = project_dir(project) if project else None
    if pdir:
        new_chat["project"] = pdir.name
        if msg["content"].strip():
            # shortcut: retrieves on this question alone; add the previous question if follow-ups like "and the second one?" miss
            msg["evidence"] = retrieve(pdir, msg["content"])
    return StreamingHttpResponse(reply_stream(cid, msg, new_chat), content_type="application/x-ndjson")


@require_http_methods(["POST"])
def summary(request, cid):
    """Start a new summary chat over a category's history: all time, chosen chats, or a time range."""
    body = json.loads(request.body)
    category = body.get("category")
    if category not in SUMMARY_PROMPTS:
        return JsonResponse({"error": "Summaries are for work and research chats."}, status=400)
    chosen = {str(x) for x in body.get("chats") or []}
    start, end = (float(body[k]) if body.get(k) else None for k in ("from", "to"))  # epoch seconds

    parts = []
    for f in reversed(chat_files()):  # oldest chat first
        data = json.loads(f.read_text(encoding="utf-8"))
        if data.get("category", "misc") != category or data.get("summary") or (chosen and f.stem not in chosen):
            continue
        lines, mtime = [], f.stat().st_mtime
        for m in data["messages"]:
            ts = m.get("ts", mtime)  # messages saved before timestamps existed use the chat's last change
            extras = "".join(f" [attached {x['name']}]" for x in m.get("files", [])) + " [image]" * len(m.get("images", []))
            if m["role"] in ("user", "assistant") and (m["content"] or extras) \
                    and (start is None or ts >= start) and (end is None or ts <= end):
                lines.append(f"[{datetime.fromtimestamp(ts):%Y-%m-%d %H:%M}] {m['role']}: {m['content']}{extras}")
        if lines:
            parts.append(f"## Chat: {data['title']}\n\n" + "\n\n".join(lines))
    if not parts:
        return JsonResponse({"error": "No messages match that selection."}, status=400)

    day = lambda t: f"{datetime.fromtimestamp(t):%Y-%m-%d}" if t else "…"
    picked = f"{len(parts)} selected chat" + "s" * (len(parts) != 1)
    scope = picked if chosen else f"{day(start)} to {day(end)}" if start or end else "all time"
    # shortcut: the whole history goes into one prompt; switch to per-chat summaries first if it outgrows the context window
    msg = {"role": "user", "content": f"{SUMMARY_PROMPTS[category]}\n\nScope: {scope}.", "ts": time.time(),
           "files": [{"name": f"{category}-history.md", "text": "\n\n".join(parts)}]}
    new_chat = {"title": f"📝 {category.title()} summary · {scope}", "category": category, "summary": True}
    return StreamingHttpResponse(reply_stream(cid, msg, new_chat), content_type="application/x-ndjson")


urlpatterns = [
    path("", index),
    path("api/chats", chat_list),
    path("api/chats/<uuid:cid>", chat_detail),  # uuid converter also blocks path traversal in filenames
    path("api/chats/<uuid:cid>/send", send),
    path("api/chats/<uuid:cid>/summary", summary),
    path("api/chats/<uuid:cid>/<int:msg>/images/<int:idx>", attachment, {"kind": "images"}),
    path("api/chats/<uuid:cid>/<int:msg>/files/<int:idx>", attachment, {"kind": "files"}),
    path("api/library", library),
    path("api/projects", project_list),
    path("api/projects/<uuid:pid>", project_detail),
    path("api/projects/<uuid:pid>/docs", project_upload),
    path("api/projects/<uuid:pid>/docs/<uuid:doc>", project_doc),
    path("api/skills", skill_list),
    path("api/skills/<str:name>", skill_detail),
]

if __name__ == "__main__":
    from django.core.management import execute_from_command_line

    execute_from_command_line(sys.argv)
