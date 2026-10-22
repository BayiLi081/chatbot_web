"""Single-file Django ChatGPT-style app backed by the workstation's Ollama.

Setup: cp .env.example .env   then edit .env for your machine (real environment variables override it).
Run:  python chat.py runserver   then open http://127.0.0.1:8000
Needs Ollama at OLLAMA_URL, e.g. an SSH tunnel: laptop 127.0.0.1:11435 -> workstation 127.0.0.1:11434.
"""
import base64
import io
import json
import math
import os
import re
import shutil
import subprocess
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
# ~1,000 pages of papers: every question re-reads every passage, and the knowledge graph takes minutes per PDF
MAX_PROJECT_PDFS = 50
UPLOAD_TYPES = {".pdf", ".txt", ".md", ".html", ".htm", ".epub"}  # all but PDF are converted to PDF on upload
# learning hubs judge a new paper's fit against how well the hub's own papers fit each other, because raw
# similarities differ between embedding models. Calibrated on qwen3-embedding: related-field papers score ~0.65
TOPIC_ON, TOPIC_BORDERLINE = 0.8, 0.55
TITLE_PROMPT = """Reply with only a short title (3 to 7 words) naming the topics of the conversation whose user messages
are listed below, main topic first. Use the language of the messages. No quotes and no full stop."""
OVERVIEW_CHARS = 60000  # ~15k tokens of paper text for the paper-overview skill
NAME_PROMPT = """Reply with only a short descriptive file name (at most 12 words) for the document below, based on its content.
For a paper use "FirstAuthorSurname Year - Short title". No file extension, quotes or explanation.

"""
GROUNDED_PROMPT = """Answer the question using only the evidence passages below (and knowledge-graph results, if you look any up),
which come from the user's project documents.
After every claim, cite the passage(s) it comes from by number in square brackets, like [2] or [1][3].
If the passages do not contain the answer, say so plainly instead of guessing.

<evidence>
{evidence}
</evidence>

Question: {question}"""
GRAPH_JSON = Path("graph/graphify-out/graph.json")  # inside a project folder
GRAPH_BUILDS = set()  # ids of projects whose knowledge graph is being built
GRAPH_PROMPT = """This project's PDFs also have a knowledge graph of their concepts, methods, datasets and findings.
For questions about how things relate, compare or connect across the PDFs, call query_graph first and use what it returns
alongside the evidence passages. Cite graph facts by PDF name and page."""
GRAPH_TOOL = {"type": "function", "function": {
    "name": "query_graph",
    "description": "Search the knowledge graph of this project's PDFs. Returns matching concepts and their relations, "
                   "each with its PDF and page.",
    "parameters": {"type": "object", "required": ["question"], "properties": {"question": {"type": "string"}}},
}}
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


def ask(instructions, text):
    """One chat-model reply. No thinking: these run while the user waits for an upload. Raises OSError/ValueError/KeyError."""
    payload = json.dumps({"model": MODEL, "stream": False, "think": False, "messages": [
        {"role": "system", "content": instructions}, {"role": "user", "content": text}]})
    req = urllib.request.Request(f"{OLLAMA}/api/chat", payload.encode(), {"Content-Type": "application/json"})
    with urllib.request.urlopen(req, timeout=900) as r:
        return json.load(r)["message"]["content"]


def page_text(doc):
    """A PDF's text with a "## Page N" heading per page, so the model can say where things are."""
    return "\n\n".join(f"## Page {n}\n\n{page.get_text()}" for n, page in enumerate(doc, 1))


def paper_overview(skill, text):
    """The paper-overview skill's structured overview, or None if the model says this PDF is not an academic paper."""
    refs = list(re.finditer(r"\n\s*(?:references|bibliography)\s*\n", text, re.I))
    text = text[:refs[-1].start()] if refs else text  # the reference list would crowd out the conclusions
    # shortcut: long papers lose their middle to fit the context window; summarise per section if methods go missing
    if len(text) > OVERVIEW_CHARS:
        text = f"{text[:OVERVIEW_CHARS // 2]}\n\n[… middle of the paper omitted …]\n\n{text[-OVERVIEW_CHARS // 2:]}"
    reply = ask(skill["body"], text).strip()
    return None if reply.startswith("NOT_A_PAPER") else reply


def chat_title(messages):
    """A short title naming the chat's topics, from what the user asked; None if the model gives none."""
    asked = [" ".join(m["content"].split())[:300] + "".join(f" [attached {x['name']}]" for x in m.get("files", []))
             for m in messages if m["role"] == "user"]
    try:
        lines = ask(TITLE_PROMPT, "\n".join(f"- {a}" for a in asked if a.strip())[-4000:]).strip().splitlines()
    except (OSError, ValueError, KeyError):
        return None  # keep the current title
    return " ".join(lines[0].split()).strip("\"'*#. ")[:60] or None if lines else None


def parse_overview(text):
    """The paper-overview skill's Markdown as JSON-ready fields; missing ones become None."""
    parts = re.split(r"^##\s+(.+?)\s*$", text, flags=re.M)  # ["", heading, body, heading, body, ...]
    sections = {h.lower(): b.strip() for h, b in zip(parts[1::2], parts[2::2])}
    # "- **Title:** x", also the "**Title**: x" some models write
    meta = {k.strip().lower(): v.strip() for k, v in
            re.findall(r"^\s*[-*]\s*\*\*([^*]+?):?\*\*:?\s*(.*)$", sections.get("meta information", ""), re.M)}
    given = lambda v: None if not v or v.lower().strip(" .") in ("not stated", "not in the text", "no abstract") else v
    # four digits only; overviews written before the Year line existed take it from Published
    year = re.search(r"\b\d{4}\b", given(meta.get("year")) or given(meta.get("published")) or "")
    keywords = meta.get("keywords", "")
    return {
        "title": given(meta.get("title")),
        "published": given(meta.get("published")),
        "year": int(year[0]) if year else None,
        "keywords": [k.strip() for k in re.split(r"[,;]", keywords.replace("(suggested)", "")) if given(k.strip())],
        "keywords_suggested": "(suggested)" in keywords,
        "abstract": given(sections.get("abstract")),
        "method": given(sections.get("method")),
        "conclusions": re.findall(r"^\s*[-*]\s+(.+)$", sections.get("conclusions", ""), re.M),
    }


def topic_text(overview, chunks):
    """What a paper is about, for topic comparison: its overview's title, keywords, abstract and method, else its opening."""
    o = parse_overview(overview) if overview else {}
    return "\n".join(filter(None, [o.get("title"), ", ".join(o.get("keywords", [])), o.get("abstract"), o.get("method")])) \
        or " ".join(c["text"] for c in chunks[:6])


def doc_topic_texts(pdir, docs):
    """(docs that have text, their topic texts); scanned PDFs have no text to compare."""
    texts = [topic_text(d.get("overview"), json.loads((pdir / f"{d['id']}.json").read_text(encoding="utf-8"))) for d in docs]
    return [d for d, t in zip(docs, texts) if t], [t for t in texts if t]


def topic_fit(pdir, docs, text):
    """How well a new paper fits a learning hub's existing docs; None if there is nothing to compare."""
    docs, texts = doc_topic_texts(pdir, docs)
    if not docs or not text:
        return None
    vecs = embed(texts + [text])
    return fit_against(vecs[:-1], vecs[-1], docs)


def check_all_topics(pdir, docs):
    """{doc id: topic check against all the other docs}, for a project being converted into a learning hub."""
    docs, texts = doc_topic_texts(pdir, docs)
    if len(docs) < 2:
        return {}
    vecs = embed(texts)
    return {d["id"]: fit_against(np.delete(vecs, i, 0), vecs[i], docs[:i] + docs[i + 1:]) for i, d in enumerate(docs)}


def fit_against(hub, new, docs):
    """Topic check of one paper's embedding `new` against the hub's embeddings `hub` (rows matching `docs`)."""
    unit = lambda v: v / np.linalg.norm(v)
    sims, fit = hub @ new, float(new @ unit(hub.mean(0)))  # fit: similarity to the hub's centre
    result = {"fit": round(fit, 3), "closest": [{"id": docs[i]["id"], "name": docs[i]["name"], "similarity": round(float(sims[i]), 3)}
                                                for i in np.argsort(-sims)[:3]]}
    if len(docs) >= 2:  # a single paper is no baseline for how close this hub's papers usually are
        typical = float(np.median([hub[i] @ unit(np.delete(hub, i, 0).mean(0)) for i in range(len(hub))]))
        ratio = fit / typical
        result |= {"typical": round(typical, 3),
                   "verdict": "on topic" if ratio >= TOPIC_ON else "borderline" if ratio >= TOPIC_BORDERLINE else "off topic"}
    return result


def suggest_name(chunks):
    """A descriptive file name from the chat model's reading of the first passages. Raises OSError/ValueError/KeyError if unavailable."""
    text = " ".join(c["text"] for c in chunks[:8])[:8000]
    reply = ask(NAME_PROMPT, text).strip().splitlines()
    # the name is shown and sent as a download name, so drop quotes, markdown and characters Windows forbids
    name = " ".join(re.sub(r'[\\/:*?"<>|`#]', " ", reply[0] if reply else "").split()).strip("'. ")[:100]
    return re.sub(r"\.pdf$", "", name, flags=re.I) + ".pdf" if name else None


def graphify(pdir, *args, timeout=None):
    """Run the graphify CLI (from requirements.txt) in the project's graph folder, against this app's Ollama."""
    env = {"OLLAMA_API_KEY": "ollama", **os.environ, "OLLAMA_BASE_URL": f"{OLLAMA}/v1",
           "GRAPHIFY_NO_AUTO_REFRESH": "1"}  # otherwise graphify rewrites the user's installed agent skills
    return subprocess.run([sys.executable, "-m", "graphify", *args], cwd=pdir / "graph", env=env, capture_output=True,
                          text=True, encoding="utf-8", errors="replace", timeout=timeout)


def build_graph(pdir):
    """Knowledge graph of the project's PDFs, extracted by the chat model. Returns graphify's finished process."""
    src = pdir / "graph"
    src.mkdir(exist_ok=True)
    for d in json.loads((pdir / "project.json").read_text(encoding="utf-8"))["docs"]:
        f = src / f"{d['id']}.md"
        if not f.exists():  # page headings let every graph fact keep its page
            with pymupdf.open(pdir / f"{d['id']}.pdf") as doc:
                f.write_text(f"# {d['name']}\n\n{page_text(doc)}", encoding="utf-8")
    # graphify refuses to shrink a graph after a PDF is removed; its cache keeps the rebuild of unchanged PDFs instant
    (pdir / GRAPH_JSON).unlink(missing_ok=True)
    r = graphify(pdir, "extract", ".", "--backend", "ollama", "--model", MODEL, "--max-concurrency", "1")
    return r if r.returncode else graphify(pdir, "export", "html")


def query_graph(pdir, question):
    try:
        r = graphify(pdir, "query", question, "--budget", "1500", timeout=120)
        out = r.stdout if r.returncode == 0 else f"Graph search failed: {r.stderr.strip()[-500:]}"
    except (OSError, subprocess.TimeoutExpired) as e:
        out = f"Graph search failed: {e}"
    for d in json.loads((pdir / "project.json").read_text(encoding="utf-8"))["docs"]:
        out = out.replace(f"{d['id']}.md", d["name"])  # graph sources are the text files named by doc id
    return out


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


def retrieve(pdir, question, only=()):
    """Top passages for the question (from the `only` doc ids if given): BM25 and embedding rankings merged by reciprocal rank fusion."""
    # shortcut: loads every passage per question; fine for a few thousand pages, move to a vector DB beyond that
    passages, vec_rows, vec_idx = [], [], []
    for doc in json.loads((pdir / "project.json").read_text(encoding="utf-8"))["docs"]:
        if only and doc["id"] not in only:
            continue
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


def chat_request(messages, skills, tools, graph=False):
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
    system, specs = [], []
    if skills:
        system.append(SKILL_PROMPT + "\n".join(f"- {name}: {s['description']}" for name, s in skills.items()))
        specs.append({"type": "function", "function": {
            "name": "load_skill",
            "description": "Load the full instructions of one skill.",
            "parameters": {"type": "object", "required": ["name"],
                           "properties": {"name": {"type": "string", "enum": list(skills)}}},
        }})
    if graph:
        system.append(GRAPH_PROMPT)
        specs.append(GRAPH_TOOL)
    if system:
        payload["messages"] = [{"role": "system", "content": "\n\n".join(system)}] + history
    if tools and specs:
        payload["tools"] = specs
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
        body = json.loads(request.body)
        name = str(body.get("name", "")).strip()[:100]
        if not name:
            return JsonResponse({"error": "A project needs a name."}, status=400)
        pid = str(uuid.uuid4())
        (PROJECTS / pid).mkdir()
        # a learning hub is a project whose uploads also get a topic check against its earlier papers
        save(PROJECTS / pid / "project.json", {"name": name, "docs": [], **({"kind": "hub"} if body.get("kind") == "hub" else {})})
        return JsonResponse({"id": pid})
    projects = []
    for f in PROJECTS.glob("*/project.json"):
        meta = json.loads(f.read_text(encoding="utf-8"))
        projects.append({"id": f.parent.name, "name": meta["name"], "docs": len(meta["docs"]), "kind": meta.get("kind", "project")})
    return JsonResponse(sorted(projects, key=lambda p: p["name"].lower()), safe=False)


@require_http_methods(["GET", "PATCH", "DELETE"])
def project_detail(request, pid):
    pdir = project_dir(pid)
    if not pdir:
        return JsonResponse({"error": "not found"}, status=404)
    if request.method == "DELETE":
        shutil.rmtree(pdir)  # its chats are kept; without the project they become ordinary chats
        return JsonResponse({})
    if request.method == "PATCH":  # convert into a learning hub, checking every paper's topic against all the others
        if json.loads(request.body).get("kind") != "hub":
            return JsonResponse({"error": "A project can only be converted into a learning hub (kind: hub)."}, status=400)
        try:  # outside the lock: embedding takes a while, and uploads must still be able to finish
            topics = check_all_topics(pdir, json.loads((pdir / "project.json").read_text(encoding="utf-8"))["docs"])
        except (OSError, ValueError, KeyError) as e:
            return JsonResponse({"error": f"Could not check the papers' topics: embedding failed ({e}). Nothing was changed."},
                                status=502)
        with PROJECT_LOCK:
            meta = json.loads((pdir / "project.json").read_text(encoding="utf-8"))
            meta["kind"] = "hub"
            for d in meta["docs"]:
                if d["id"] in topics:
                    d["topic"] = topics[d["id"]]
            save(pdir / "project.json", meta)
    graph = "building" if pdir.name in GRAPH_BUILDS else "ready" if (pdir / GRAPH_JSON).exists() else "none"
    return JsonResponse({"id": pdir.name, **json.loads((pdir / "project.json").read_text(encoding="utf-8")), "graph": graph,
                         "max_docs": MAX_PROJECT_PDFS})


def project_overviews(request, pid):
    """Every paper overview in the project as one JSON download."""
    pdir = project_dir(pid)
    if not pdir:
        return JsonResponse({"error": "not found"}, status=404)
    meta = json.loads((pdir / "project.json").read_text(encoding="utf-8"))
    papers = [{"id": d["id"], "file": d["name"], "uploaded_as": d.get("original_name", d["name"]), "pages": d["pages"],
               **parse_overview(d["overview"])} for d in meta["docs"] if d.get("overview")]
    data = json.dumps({"project": meta["name"], "papers": papers}, ensure_ascii=False, indent=2).encode()
    return FileResponse(io.BytesIO(data), as_attachment=True, filename=f"{meta['name']} - paper overviews.json",
                        content_type="application/json")


@require_http_methods(["GET", "POST"])
def project_graph(request, pid):
    """GET: the interactive graph page. POST: build or rebuild the knowledge graph (slow: the chat model reads every PDF)."""
    pdir = project_dir(pid)
    if not pdir:
        return JsonResponse({"error": "not found"}, status=404)
    if request.method == "GET":
        page = pdir / GRAPH_JSON.with_name("graph.html")
        if not page.exists():
            return JsonResponse({"error": "not found"}, status=404)
        r = FileResponse(open(page, "rb"), content_type="text/html")
        r["Content-Security-Policy"] = "sandbox allow-scripts"  # labels come from PDFs: keep them away from this app's API
        return r
    with PROJECT_LOCK:
        if pdir.name in GRAPH_BUILDS:
            return JsonResponse({"error": "The knowledge graph is already being built."}, status=409)
        GRAPH_BUILDS.add(pdir.name)
    try:
        r = build_graph(pdir)
    finally:
        GRAPH_BUILDS.discard(pdir.name)
    if r.returncode:
        return JsonResponse({"error": f"Building the knowledge graph failed:\n{r.stderr.strip()[-800:]}"}, status=502)
    return JsonResponse({})


@require_http_methods(["POST"])
def project_upload(request, pid):
    """Extract a document's text per page, split it into passages and embed them (keyword-only if embedding fails),
    then name it, write an academic paper's overview with the paper-overview skill and, in a learning hub, check its topic."""
    pdir = project_dir(pid)
    upload = request.FILES.get("pdf")
    if not pdir or not upload:
        return JsonResponse({"error": "Send one file as the 'pdf' field to an existing project."}, status=400)
    ext = Path(upload.name).suffix.lower()
    if ext not in UPLOAD_TYPES:
        return JsonResponse({"error": "Upload a PDF, TXT, Markdown, HTML or EPUB file."}, status=400)
    project = json.loads((pdir / "project.json").read_text(encoding="utf-8"))
    # shortcut: checked before the slow work, so uploads running in two tabs at once can pass the cap by a few
    if len(project["docs"]) >= MAX_PROJECT_PDFS:
        return JsonResponse({"error": f"This project already has the maximum of {MAX_PROJECT_PDFS} PDFs. "
                                      "Remove some, or start another project."}, status=400)
    data = upload.read()
    try:
        if ext != ".pdf":  # stored, viewed and cited by page like every other document
            with pymupdf.open(stream=data, filetype=ext[1:]) as doc:
                data = doc.convert_to_pdf()
        pages, chunks = extract_chunks(data)
    except (RuntimeError, ValueError) as e:  # pymupdf raises RuntimeError subclasses for broken files
        return JsonResponse({"error": f"Could not read {upload.name} ({e})."}, status=400)
    doc_id = str(uuid.uuid4())
    entry = {"id": doc_id, "name": upload.name, "pages": pages, "chunks": len(chunks), "embedded": False}
    if ext != ".pdf":
        entry |= {"name": f"{Path(upload.name).stem}.pdf", "original_name": upload.name}
    if not chunks:
        entry["warning"] = "No text found. This looks like a scanned PDF, and OCR isn't supported yet."
    else:
        try:
            np.save(pdir / f"{doc_id}.npy", embed([c["text"] for c in chunks]))
            entry["embedded"] = True
        except (OSError, ValueError, KeyError) as e:
            entry["warning"] = (f"Keyword search only: embedding failed ({e}). "
                                f"Run `ollama pull {EMBED_MODEL}` on the workstation, then upload this PDF again.")
        try:
            entry["name"] = suggest_name(chunks) or entry["name"]
            entry["original_name"] = upload.name
        except (OSError, ValueError, KeyError):
            pass  # chat model unavailable: the uploaded file name is kept
        skill = load_skills().get("paper-overview")  # uninstall or override the skill to change this step
        if skill:
            try:
                with pymupdf.open(stream=data, filetype="pdf") as doc:
                    overview = paper_overview(skill, page_text(doc))
                if overview:
                    entry["overview"] = overview
            except (OSError, ValueError, KeyError) as e:
                entry["warning"] = f"{entry.get('warning', '')} No paper overview: the chat model failed ({e}).".strip()
        if project.get("kind") == "hub":
            try:
                topic = topic_fit(pdir, project["docs"], topic_text(entry.get("overview"), chunks))
                if topic:
                    entry["topic"] = topic
            except (OSError, ValueError, KeyError) as e:
                entry["warning"] = f"{entry.get('warning', '')} No topic check: embedding failed ({e}).".strip()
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
        meta = json.loads((pdir / "project.json").read_text(encoding="utf-8"))
        name = next((d["name"] for d in meta["docs"] if d["id"] == str(doc)), None)  # the viewer saves under this name
        return FileResponse(open(pdir / f"{doc}.pdf", "rb"), content_type="application/pdf", filename=name)
    with PROJECT_LOCK:
        meta = json.loads((pdir / "project.json").read_text(encoding="utf-8"))
        meta["docs"] = [d for d in meta["docs"] if d["id"] != str(doc)]
        save(pdir / "project.json", meta)
    for suffix in (".pdf", ".json", ".npy"):
        (pdir / f"{doc}{suffix}").unlink(missing_ok=True)
    (pdir / "graph" / f"{doc}.md").unlink(missing_ok=True)  # leaves the graph at the next rebuild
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
        pdir = project_dir(data["project"]) if data.get("project") else None
        graph = bool(pdir) and (pdir / GRAPH_JSON).exists()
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
                    if call["function"].get("name") == "query_graph" and graph:
                        question = str(call["function"]["arguments"].get("question", ""))
                        data["messages"].append({"role": "tool", "tool_name": "query_graph",
                                                 "content": query_graph(pdir, question), "graph": question})
                        yield json.dumps({"graph": question}).encode() + b"\n"
                        continue
                    name = str(call["function"]["arguments"].get("name", ""))
                    instructions = skills[name]["body"] if name in skills else f"No skill named {name!r}."
                    data["messages"].append({"role": "tool", "tool_name": "load_skill", "content": instructions, "skill": name})
                    yield json.dumps({"skill": name}).encode() + b"\n"
                req = chat_request(data["messages"], skills, rounds_left > 0, graph)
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
            # retitled after every reply so the sidebar names the discussion's topics, not just its first question
            title = None if data.get("summary") else chat_title(data["messages"])
            if title:
                data["title"] = title
                yield json.dumps({"title": title}).encode() + b"\n"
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
        if body.get("docs"):  # the PDFs this question is limited to, shown on the message
            msg["docs"] = [{"id": str(d["id"]), "name": str(d["name"])} for d in body["docs"]]
        if msg["content"].strip():
            # shortcut: retrieves on this question alone; add the previous question if follow-ups like "and the second one?" miss
            msg["evidence"] = retrieve(pdir, msg["content"], {d["id"] for d in msg.get("docs", [])})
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
    path("api/projects/<uuid:pid>/graph", project_graph),
    path("api/projects/<uuid:pid>/overviews", project_overviews),
    path("api/skills", skill_list),
    path("api/skills/<str:name>", skill_detail),
]

if __name__ == "__main__":
    from django.core.management import execute_from_command_line

    execute_from_command_line(sys.argv)
