"""Run: python test_chat.py  (no Ollama or tunnel needed; the HTTP call is faked)."""
import io
import json
import os
import tempfile
from pathlib import Path
import urllib.error
from unittest import mock

os.environ["CHAT_DIR"] = tempfile.mkdtemp()
os.environ["SKILLS_DIR"] = skills_dir = tempfile.mkdtemp()
os.environ["BUNDLED_SKILLS_DIR"] = bundled_skills_dir = tempfile.mkdtemp()
os.environ["PROJECT_DIR"] = tempfile.mkdtemp()
import chat  # configures settings
import django

django.setup()
from django.test import Client

sent = []


def ndjson(*lines):
    return io.BytesIO(b"".join(json.dumps(x).encode() + b"\n" for x in lines))


VOCAB = ("street", "view", "gps", "jakarta", "pings", "graph")


def fake_urlopen(req, timeout):
    payload = json.loads(req.data)
    if payload.get("stream") is False:  # one-shot replies (titles, file names, overviews) are faked by the tests that need them
        raise urllib.error.URLError("no one-shot model here")
    if req.full_url.endswith("/api/embed"):  # toy embedding: counts of a few topic words
        return ndjson({"embeddings": [[t.lower().count(w) + 0.01 for w in VOCAB] for t in payload["input"]]})
    sent.append(payload)
    if "tools" in payload and payload["messages"][-1]["role"] == "user":  # model decides to load a skill
        return ndjson({"message": {"thinking": "needs skill"}},
                      {"message": {"content": "", "tool_calls": [{"function": {"name": "load_skill", "arguments": {"name": "demo"}}}]}})
    return ndjson({"message": {"thinking": "hmm"}}, {"message": {"content": "a "}}, {"message": {"content": "cat"}}, {"done": True})


c = Client(HTTP_HOST="127.0.0.1")
cid = "0b5e5f0e-1c2d-4e3f-8a9b-0c1d2e3f4a5b"
url = f"/api/chats/{cid}/send"
post = lambda text, **kw: c.post(url, {"text": text, **kw}, content_type="application/json")
with mock.patch("chat.urllib.request.urlopen", fake_urlopen):
    assert post("what is\nthis?", images=["aW1n"]).getvalue().count(b"\n") == 4
    post("and now?").getvalue()
    # Stop button: browser disconnects after the first chunk; the partial reply must still be saved
    r = post("stop early")
    next(iter(r.streaming_content))
    r.close()

# second turn carries history, without the display-only thinking; no skills -> no system prompt or tools
assert sent[1]["messages"] == [
    {"role": "user", "content": "what is\nthis?", "images": ["aW1n"]},
    {"role": "assistant", "content": "a cat"},
    {"role": "user", "content": "and now?"},
], sent[1]["messages"]
assert sent[0]["think"] == chat.THINK and "tools" not in sent[0]

assert c.get("/api/chats").json() == [{"id": cid, "title": "what is this?", "category": "misc", "summary": False, "project": None}]

# chat titles name the discussion's topics: rewritten after every reply from all the user's questions
titles = []


def titled(req, timeout):
    payload = json.loads(req.data)
    if payload.get("stream") is False:
        titles.append(payload["messages"][1]["content"])
        return ndjson({"message": {"content": '"Cat photos and dog breeds."\nBecause you asked about both.'}})
    return fake_urlopen(req, timeout)


tid = "7c9e6679-7425-40de-944b-e07fc1f90ae7"
with mock.patch("chat.urllib.request.urlopen", titled):
    c.post(f"/api/chats/{tid}/send", {"text": "what is this cat?"}, content_type="application/json").getvalue()
    out = c.post(f"/api/chats/{tid}/send", {"text": "which dog breed?"}, content_type="application/json").getvalue()
assert titles[-1] == "- what is this cat?\n- which dog breed?" and b'{"title": "Cat photos and dog breeds"}' in out, (titles, out)
assert c.get(f"/api/chats/{tid}").json()["title"] == "Cat photos and dog breeds"
assert c.delete(f"/api/chats/{tid}").status_code == 200
msgs = c.get(f"/api/chats/{cid}").json()["messages"]
assert len(msgs) == 6 and msgs[1]["thinking"] == "hmm" and all("ts" in m for m in msgs), msgs
assert {k: msgs[-1][k] for k in ("role", "content", "thinking")} == {"role": "assistant", "content": "", "thinking": "hmm"}

assert c.get("/api/chats/..%2F..%2Fetc%2Fpasswd").status_code == 404
assert c.delete(f"/api/chats/{cid}").status_code == 200 and c.get("/api/chats").json() == []

# --- skills
(Path(skills_dir) / "demo").mkdir()
(Path(skills_dir) / "demo" / "SKILL.md").write_text("---\nname: demo\ndescription: 'Demo: a test skill'\n---\nAlways answer in haiku.\n")
assert c.get("/api/skills").json() == [{"name": "demo", "description": "Demo: a test skill", "bundled": False}]

sent.clear()
with mock.patch("chat.urllib.request.urlopen", fake_urlopen):
    out = post("describe a cat").getvalue()  # model calls load_skill itself
assert b'{"skill": "demo"}' in out
assert "- demo: Demo: a test skill" in sent[0]["messages"][0]["content"]
assert sent[0]["tools"][0]["function"]["parameters"]["properties"]["name"]["enum"] == ["demo"]
assert [m["role"] for m in sent[1]["messages"]] == ["system", "user", "assistant", "tool"]
assert sent[1]["messages"][-1] == {"role": "tool", "content": "Always answer in haiku.", "tool_name": "load_skill"}

sent.clear()
with mock.patch("chat.urllib.request.urlopen", fake_urlopen):
    out = post("/demo describe a dog").getvalue()  # user forces the skill
assert len(sent) == 1 and b'{"skill": "demo"}' in out
assert [m["role"] for m in sent[0]["messages"]][-3:] == ["user", "assistant", "tool"]

msgs = c.get(f"/api/chats/{cid}").json()["messages"]
assert [(m["role"], m.get("skill")) for m in msgs] == [
    ("user", None), ("assistant", None), ("tool", "demo"), ("assistant", None),
    ("user", None), ("assistant", None), ("tool", "demo"), ("assistant", None),
], msgs

# --- text files + library
import shutil
import threading
import uuid

shutil.rmtree(Path(skills_dir) / "demo")
c.delete(f"/api/chats/{cid}")
sent.clear()
with mock.patch("chat.urllib.request.urlopen", fake_urlopen):
    post("", images=["aW1n", "Ym9v"], files=[{"name": "notes.md", "text": "# GPS\nfeb"}]).getvalue()
    post("next", files=[{"name": "b.csv", "text": "x,y"}]).getvalue()
# file text reaches the model inlined, but is stored apart from the typed text
assert sent[0]["messages"][0]["content"] == '\n\n<file name="notes.md">\n# GPS\nfeb\n</file>', sent[0]
assert c.get(f"/api/chats/{cid}").json()["messages"][0]["content"] == ""
assert c.get("/api/chats").json()[0]["title"] == "notes.md"

lib = c.get("/api/library").json()
assert [(x["msg"], x["kind"], x["idx"], x.get("name")) for x in lib] == [
    (0, "images", 0, None), (0, "images", 1, None), (0, "files", 0, "notes.md"), (2, "files", 0, "b.csv")], lib
base = f"/api/chats/{cid}"
assert c.get(f"{base}/0/images/1").content == b"boo"
r = c.get(f"{base}/0/files/0")
assert r.content.decode() == "# GPS\nfeb" and r["X-Content-Type-Options"] == "nosniff"
assert c.get(f"{base}/0/images/9").status_code == 404 and c.get(f"{base}/1/files/0").status_code == 404

assert c.delete(f"{base}/0/images/0").status_code == 200
assert c.delete(f"{base}/0/files/0").status_code == 200
m0 = c.get(base).json()["messages"][0]
assert m0["images"] == ["Ym9v"] and "files" not in m0, m0

# a reply still streaming would save over the edit, so deletes are refused until it finishes
lock = chat.SEND_LOCKS.setdefault(uuid.UUID(cid), threading.Lock())
with lock:
    assert c.delete(f"{base}/2/files/0").status_code == 409
    assert c.delete(base).status_code == 409
assert c.delete(f"{base}/2/files/0").status_code == 200
assert [x["kind"] for x in c.get("/api/library").json()] == ["images"]

# --- install / uninstall skills
import time

skill = "---\nname: haiku\ndescription: Answer in haiku\n---\nThree lines."
install = lambda text, **kw: c.post("/api/skills", {"text": text, **kw}, content_type="application/json")
assert install(skill).json() == {"name": "haiku"}
assert install(skill).status_code == 409  # already installed: the page asks before replacing
assert install(skill.replace("Three", "Five"), replace=True).status_code == 200
assert chat.load_skills()["haiku"]["body"] == "Five lines."
for bad in ("no header", "---\nname: ../evil\ndescription: x\n---\nhi", "---\nname: ok\n---\nno description"):
    assert install(bad).status_code == 400, bad
assert not (Path(skills_dir).parent / "evil").exists()
assert c.delete("/api/skills/haiku").status_code == 200 and not (Path(skills_dir) / "haiku").exists()
assert c.delete("/api/skills/haiku").status_code == 404

# --- categories
json_post = lambda u, body: c.post(u, body, content_type="application/json")
wid, rid = str(uuid.uuid4()), str(uuid.uuid4())
with mock.patch("chat.urllib.request.urlopen", fake_urlopen):
    json_post(f"/api/chats/{wid}/send", {"text": "plan sprint", "category": "work"}).getvalue()
    json_post(f"/api/chats/{wid}/send", {"text": "ship it", "category": "life"}).getvalue()  # category only applies to new chats
    json_post(f"/api/chats/{rid}/send", {"text": "GNN idea", "category": "bogus"}).getvalue()
categories = lambda: {x["id"]: x["category"] for x in c.get("/api/chats").json()}
assert categories()[wid] == "work" and categories()[rid] == "misc"
patch = lambda i, cat: c.patch(f"/api/chats/{i}", {"category": cat}, content_type="application/json")
assert patch(rid, "research").status_code == 200 and categories()[rid] == "research"
assert patch(rid, "nope").status_code == 400 and patch(str(uuid.uuid4()), "work").status_code == 404

# --- summaries
chat_dir = Path(os.environ["CHAT_DIR"])
f = chat_dir / f"{wid}.json"
data = json.loads(f.read_text())
data["messages"][0]["ts"] = data["messages"][1]["ts"] = 1_000_000_000  # backdate "plan sprint" to 2001
f.write_text(json.dumps(data))
(chat_dir / f"{uuid.uuid4()}.json").write_text(json.dumps(  # chat saved before timestamps existed
    {"title": "old", "category": "work", "messages": [{"role": "user", "content": "legacy note"}]}))

summarise = lambda i, **kw: json_post(f"/api/chats/{i}/summary", kw)
last_prompt = lambda: sent[-1]["messages"][-1]["content"]
sid = str(uuid.uuid4())
with mock.patch("chat.urllib.request.urlopen", fake_urlopen):
    summarise(sid, category="work").getvalue()
    p = last_prompt()
    assert p.startswith(chat.SUMMARY_PROMPTS["work"]) and "Scope: all time." in p, p
    assert all(s in p for s in ("plan sprint", "ship it", "legacy note", "[2001-09-0")) and "GNN idea" not in p, p
    s = c.get(f"/api/chats/{sid}").json()
    assert s["summary"] and s["category"] == "work" and s["title"] == "📝 Work summary · all time"
    assert s["messages"][0]["files"][0]["name"] == "work-history.md" and s["messages"][1]["content"] == "a cat"

    summarise(str(uuid.uuid4()), **{"category": "work", "from": 1_600_000_000, "to": time.time() + 60}).getvalue()
    p = last_prompt()
    assert "ship it" in p and "user: plan sprint" not in p and "## Chat: 📝" not in p, p  # old messages and past summaries excluded

    summarise(str(uuid.uuid4()), category="research", chats=[rid]).getvalue()
    p = last_prompt()
    assert p.startswith(chat.SUMMARY_PROMPTS["research"]) and "GNN idea" in p and "Scope: 1 selected chat." in p, p

n = len(list(chat_dir.glob("*.json")))
assert summarise(str(uuid.uuid4()), category="life").status_code == 400
assert summarise(str(uuid.uuid4()), category="work", chats=[str(uuid.uuid4())]).status_code == 400
assert len(list(chat_dir.glob("*.json"))) == n  # a refused summary creates no chat

# --- projects: PDF indexing, hybrid retrieval, grounded prompt, citations data
import pymupdf


def pdf(*pages):
    doc = pymupdf.open()
    for text in pages:
        doc.new_page().insert_textbox(pymupdf.Rect(50, 50, 550, 800), text)
    return doc.tobytes()


def upload(pid, name, data):
    return c.post(f"/api/projects/{pid}/docs", {"pdf": SimpleUploadedFile(name, data, content_type="application/pdf")})


from django.core.files.uploadedfile import SimpleUploadedFile

pid = json_post("/api/projects", {"name": "Thesis"}).json()["id"]
assert json_post("/api/projects", {"name": "  "}).status_code == 400
filler = " ".join(f"word{i}" for i in range(300))  # long page -> several overlapping passages
with mock.patch("chat.urllib.request.urlopen", fake_urlopen):
    a = upload(pid, "streetview.pdf", pdf("Street view imagery and graph neural networks for urban perception.", filler)).json()
    b = upload(pid, "gps.pdf", pdf("Intro text.", "We collected 1.2 million GPS pings in Jakarta during February.")).json()
    blank = upload(pid, "scan.pdf", pdf("")).json()
assert a["pages"] == 2 and a["chunks"] == 3 and a["embedded"], a  # 1 passage + 2 overlapping ones for 300 words
assert b["embedded"] and "warning" not in b and "scanned" in blank["warning"] and "topic" not in b  # projects: no topic check
assert upload(pid, "fake.pdf", b"not a pdf").status_code == 400
with mock.patch("chat.embed", side_effect=OSError("model not found")):
    kw = upload(pid, "kw.pdf", pdf("Keyword only GPS doc")).json()
assert not kw["embedded"] and "ollama pull" in kw["warning"]
assert b["name"] == "gps.pdf" and "original_name" not in b  # naming failed (no one-shot model in fake_urlopen): name kept
# a working chat model renames the PDF from its content; quotes and ":" are dropped, the download uses the new name
named = lambda req, timeout: (ndjson({"message": {"content": ' "Lee 2024 - GPS: pings in Jakarta.pdf"\nIt is about GPS.'}})
                              if req.full_url.endswith("/api/chat") else fake_urlopen(req, timeout))
with mock.patch("chat.urllib.request.urlopen", named):
    n = upload(pid, "scan0042.pdf", pdf("We collected GPS pings.")).json()
assert (n["name"], n["original_name"]) == ("Lee 2024 - GPS pings in Jakarta.pdf", "scan0042.pdf"), n
r = c.get(f"/api/projects/{pid}/docs/{n['id']}")
assert r["Content-Disposition"] == 'inline; filename="Lee 2024 - GPS pings in Jakarta.pdf"', r["Content-Disposition"]
r.close()
assert c.delete(f"/api/projects/{pid}/docs/{n['id']}").status_code == 200

# paper-overview skill: runs on upload when installed; the reference list and an over-long middle are cut first
import shutil

asked = []


def overview_model(req, timeout):
    if req.full_url.endswith("/api/embed"):
        return fake_urlopen(req, timeout)
    system, user = (m["content"] for m in json.loads(req.data)["messages"])
    asked.append(user)
    if system.startswith("Reply with only a short"):
        return ndjson({"message": {"content": "Tan 2023 - Safety and walking"}})
    return ndjson({"message": {"content": "NOT_A_PAPER" if "Lecture slides" in user else OVERVIEW}})


OVERVIEW = """## Meta information
- **Title:** Safety and walking
- **Published:** 12 March 2023 (online)
- **Year:** 2023
- **Keywords:** perceived safety; walking, Singapore

## Abstract
We study walking.

## Method
Negative binomial regression.

## Conclusions
- 27% more evening walking (p. 3).
- Strongest in residential areas (p. 3).
"""


shutil.copytree(chat.HERE / "skills" / "paper-overview", Path(bundled_skills_dir) / "paper-overview")
with mock.patch("chat.urllib.request.urlopen", overview_model), mock.patch("chat.OVERVIEW_CHARS", 600):
    paper = upload(pid, "x1.pdf", pdf("Safety and walking. Abstract: we study walking.", filler,
                                      "Conclusion: safer streets see more walking.\nReferences\nREFMARK Smith 2020.")).json()
    slides = upload(pid, "x2.pdf", pdf("Lecture slides week 3")).json()
assert paper["overview"].startswith("## Meta information") and "warning" not in paper, paper
assert "[… middle of the paper omitted …]" in asked[1] and "safer streets" in asked[1] and "REFMARK" not in asked[1], asked[1]
assert "overview" not in slides and "warning" not in slides
# batch export: every overview in the project as JSON fields; the year is always four digits
r = c.get(f"/api/projects/{pid}/overviews")
assert r["Content-Disposition"].startswith('attachment; filename="Thesis - paper overviews.json"'), r["Content-Disposition"]
export = json.loads(b"".join(r.streaming_content))
assert export["project"] == "Thesis" and len(export["papers"]) == 1, export
assert export["papers"][0] == {
    "id": paper["id"], "file": "Tan 2023 - Safety and walking.pdf", "uploaded_as": "x1.pdf", "pages": 3,
    "title": "Safety and walking", "published": "12 March 2023 (online)", "year": 2023,
    "keywords": ["perceived safety", "walking", "Singapore"], "keywords_suggested": False,
    "abstract": "We study walking.", "method": "Negative binomial regression.",
    "conclusions": ["27% more evening walking (p. 3).", "Strongest in residential areas (p. 3)."]}
# older overviews have no Year line (taken from Published); "**Key**:" style, "(suggested)" and "not stated" handled
old = chat.parse_overview("## Meta information\n* **Title**: Old paper\n- **Published:** Spring 2019\n"
                          "- **Keywords:** a, b (suggested)\n\n## Abstract\nNo abstract.\n\n## Method\nnot in the text\n\n"
                          "## Conclusions\n* One finding (p. 2)")
assert old == {"title": "Old paper", "published": "Spring 2019", "year": 2019, "keywords": ["a", "b"], "keywords_suggested": True,
               "abstract": None, "method": None, "conclusions": ["One finding (p. 2)"]}, old
assert chat.parse_overview("## Meta information\n- **Year:** not stated\n- **Published:** not stated")["year"] is None
with mock.patch("chat.urllib.request.urlopen", fake_urlopen):  # no usable reply: the upload still succeeds, with a warning
    failed = upload(pid, "x3.pdf", pdf("Another paper")).json()
assert "overview" not in failed and "No paper overview" in failed["warning"]
shutil.rmtree(Path(bundled_skills_dir) / "paper-overview")
for d in (paper, slides, failed):
    assert c.delete(f"/api/projects/{pid}/docs/{d['id']}").status_code == 200
assert [p["name"] for p in c.get("/api/projects").json()] == ["Thesis"] and c.get("/api/projects").json()[0]["docs"] == 4
with mock.patch("chat.MAX_PROJECT_PDFS", 4):  # full project: refused before any extraction or model call
    full = upload(pid, "fifth.pdf", pdf("One too many"))
assert full.status_code == 400 and "maximum of 4 PDFs" in full.json()["error"]
assert c.get(f"/api/projects/{pid}").json()["max_docs"] == chat.MAX_PROJECT_PDFS == 50

# retrieval: the Jakarta page ranks first, by keywords and by embedding
pdir = chat.project_dir(pid)
with mock.patch("chat.urllib.request.urlopen", fake_urlopen):
    top = chat.retrieve(pdir, "How many GPS pings were collected in Jakarta?")
assert (top[0]["name"], top[0]["page"]) == ("gps.pdf", 2) and len(top) <= chat.TOP_K, top
with mock.patch("chat.embed", side_effect=OSError("tunnel down")):  # keyword fallback still answers
    assert chat.retrieve(pdir, "Jakarta pings")[0]["name"] == "gps.pdf"
assert chat.bm25(["gps"], [["gps", "gps"], ["street"]])[1] == 0
with mock.patch("chat.urllib.request.urlopen", fake_urlopen):  # picked PDFs only, even when another matches better
    assert {p["name"] for p in chat.retrieve(pdir, "GPS pings in Jakarta", {a["id"]})} == {"streetview.pdf"}

# asking in a project chat: evidence first, then a grounded prompt that cites by number
qid = str(uuid.uuid4())
sent.clear()
with mock.patch("chat.urllib.request.urlopen", fake_urlopen):
    out = json_post(f"/api/chats/{qid}/send", {"text": "How many GPS pings in Jakarta?", "project": pid}).getvalue()
    first = json.loads(out.split(b"\n")[0])
    assert first["evidence"][0]["page"] == 2 and first["evidence"][0]["project"] == pid
    p = last_prompt()
    assert p.startswith("Answer the question using only the evidence") and "[1] gps.pdf, page 2:" in p
    assert p.endswith("Question: How many GPS pings in Jakarta?"), p
    json_post(f"/api/chats/{qid}/send", {"text": "And street view?"}).getvalue()  # project comes from the saved chat
    hist = sent[-1]["messages"]
    assert hist[0]["content"] == "How many GPS pings in Jakarta?"  # older question: no stale evidence
    assert "<evidence>" in hist[-1]["content"] and "streetview.pdf" in hist[-1]["content"]
    # ticked PDFs limit the evidence to them
    picked = json_post(f"/api/chats/{qid}/send", {"text": "Jakarta GPS?", "docs": [{"id": b["id"], "name": "gps.pdf"}]}).getvalue()
    assert {e["name"] for e in json.loads(picked.split(b"\n")[0])["evidence"]} == {"gps.pdf"}
saved = c.get(f"/api/chats/{qid}").json()
assert saved["project"] == pid and len(saved["messages"][0]["evidence"]) > 0
assert [m.get("docs") for m in saved["messages"] if m["role"] == "user"][-1] == [{"id": b["id"], "name": "gps.pdf"}]
assert "docs" not in sent[-1]["messages"][-1]  # display-only, never sent to the model
assert [x["project"] for x in c.get("/api/chats").json() if x["id"] == qid] == [pid]

# a bogus project id in a new chat is ignored, not used as a path
with mock.patch("chat.urllib.request.urlopen", fake_urlopen):
    json_post(f"/api/chats/{uuid.uuid4()}/send", {"text": "hi", "project": "../../etc"}).getvalue()
assert "evidence" not in sent[-1]["messages"][-1]["content"] and "<evidence>" not in last_prompt()

# knowledge graph: graphify reads our page-tagged text; project chats get a query_graph tool once it exists
import subprocess

runs = []


def fake_run(args, cwd, **kw):
    runs.append(args[3:])
    out = Path(cwd) / "graphify-out"
    if args[3] == "extract":
        out.mkdir(exist_ok=True)
        (out / "graph.json").write_text("{}")
    if args[3] == "export":
        (out / "graph.html").write_text("<html>graph</html>")
    return subprocess.CompletedProcess(args, 0, stdout=f"NODE Jakarta pings [src={b['id']}.md loc=Page 2]", stderr="")


def graph_model(req, timeout):  # the model asks the graph once, then answers
    payload = json.loads(req.data)
    if req.full_url.endswith("/api/embed") or payload.get("stream") is False:
        return fake_urlopen(req, timeout)
    sent.append(payload)
    if payload["messages"][-1]["role"] == "user":
        return ndjson({"message": {"content": "", "tool_calls": [{"function": {"name": "query_graph", "arguments": {"question": "Jakarta"}}}]}})
    return ndjson({"message": {"content": "From the graph."}}, {"done": True})


assert c.get(f"/api/projects/{pid}").json()["graph"] == "none"
with mock.patch("chat.subprocess.run", fake_run):
    assert c.post(f"/api/projects/{pid}/graph").status_code == 200
text = (pdir / "graph" / f"{b['id']}.md").read_text(encoding="utf-8")
assert text.startswith("# gps.pdf") and "## Page 2" in text and "Jakarta" in text, text
assert runs[0][:4] == ["extract", ".", "--backend", "ollama"] and runs[1] == ["export", "html"], runs
assert c.get(f"/api/projects/{pid}").json()["graph"] == "ready"
page = c.get(f"/api/projects/{pid}/graph")
assert page.status_code == 200 and page["Content-Security-Policy"] == "sandbox allow-scripts"
page.close()
chat.GRAPH_BUILDS.add(pid)
assert c.post(f"/api/projects/{pid}/graph").status_code == 409
chat.GRAPH_BUILDS.clear()
with mock.patch("chat.urllib.request.urlopen", graph_model), mock.patch("chat.subprocess.run", fake_run):
    out = json_post(f"/api/chats/{uuid.uuid4()}/send", {"text": "How do the papers connect?", "project": pid}).getvalue()
assert b'{"graph": "Jakarta"}' in out and runs[-1][:2] == ["query", "Jakarta"]
assert "query_graph" in [t["function"]["name"] for t in sent[-2]["tools"]] and "knowledge graph" in sent[-2]["messages"][0]["content"]
assert sent[-1]["messages"][-1]["role"] == "tool" and "src=gps.pdf loc=Page 2" in sent[-1]["messages"][-1]["content"]

r = c.get(f"/api/projects/{pid}/docs/{b['id']}")
assert r["Content-Type"] == "application/pdf" and b"".join(r.streaming_content).startswith(b"%PDF")
assert c.delete(f"/api/projects/{pid}/docs/{b['id']}").status_code == 200
assert not list(pdir.glob(f"{b['id']}.*")) and not (pdir / "graph" / f"{b['id']}.md").exists() and len(c.get(f"/api/projects/{pid}").json()["docs"]) == 3
assert c.delete(f"/api/projects/{pid}").status_code == 200 and not pdir.exists()
assert c.get(f"/api/chats/{qid}").status_code == 200  # the project's chats are kept

# learning hubs: a project kind whose uploads (any supported format) get a topic check against the earlier papers
hub = json_post("/api/projects", {"name": "SLR", "kind": "hub"}).json()["id"]
assert [(p["name"], p["kind"]) for p in c.get("/api/projects").json()] == [("SLR", "hub")]
files = [("a.txt", b"street view graph street"), ("b.md", b"# Street view\n\nstreet view graph view"),
         ("c.html", b"<h1>Graph</h1><p>street view graph graph</p><script>alert(1)</script>"),
         ("d.pdf", pdf("street view imagery and graph models")), ("e.txt", b"gps pings jakarta gps pings")]
with mock.patch("chat.urllib.request.urlopen", fake_urlopen):  # toy embeddings: e shares no topic words with a-d
    ups = [c.post(f"/api/projects/{hub}/docs", {"pdf": SimpleUploadedFile(n, data)}).json() for n, data in files]
    assert c.post(f"/api/projects/{hub}/docs", {"pdf": SimpleUploadedFile("x.docx", b"PK")}).status_code == 400
assert (ups[0]["name"], ups[0]["original_name"]) == ("a.pdf", "a.txt") and "topic" not in ups[0]  # first paper: nothing to compare
r = c.get(f"/api/projects/{hub}/docs/{ups[2]['id']}")
assert b"".join(r.streaming_content).startswith(b"%PDF") and r["Content-Disposition"] == 'inline; filename="c.pdf"'
assert "alert" not in (chat.project_dir(hub) / f"{ups[2]['id']}.json").read_text()  # scripts are not text
assert "verdict" not in ups[1]["topic"] and ups[1]["topic"]["closest"][0]["name"] == "a.pdf"  # one earlier paper: no baseline
assert ups[3]["topic"]["verdict"] == "on topic" and ups[4]["topic"]["verdict"] == "off topic", (ups[3]["topic"], ups[4]["topic"])
assert ups[4]["topic"]["fit"] < 0.2 < ups[3]["topic"]["fit"] and len(ups[4]["topic"]["closest"]) == 3
with mock.patch("chat.embed", side_effect=OSError("tunnel down")):  # the upload still works, with a warning
    late = c.post(f"/api/projects/{hub}/docs", {"pdf": SimpleUploadedFile("f.txt", b"street view")}).json()
assert "topic" not in late and "No topic check" in late["warning"]
assert c.delete(f"/api/projects/{hub}").status_code == 200

# converting a project into a hub checks every existing paper against all the others; nothing changes if that fails
conv = json_post("/api/projects", {"name": "Plain"}).json()["id"]
texts = ["street view graph", "street view view graph", "graph street view", "street street view graph", "gps pings jakarta pings"]
with mock.patch("chat.urllib.request.urlopen", fake_urlopen):
    ids = [c.post(f"/api/projects/{conv}/docs", {"pdf": SimpleUploadedFile(f"p{i}.txt", t.encode())}).json()["id"]
           for i, t in enumerate(texts)]
patch_kind = lambda kind: c.patch(f"/api/projects/{conv}", {"kind": kind}, content_type="application/json")
with mock.patch("chat.embed", side_effect=OSError("tunnel down")):
    assert patch_kind("hub").status_code == 502
assert "kind" not in c.get(f"/api/projects/{conv}").json() and patch_kind("project").status_code == 400
with mock.patch("chat.urllib.request.urlopen", fake_urlopen):
    converted = patch_kind("hub").json()
verdicts = {d["id"]: d["topic"]["verdict"] for d in converted["docs"]}
assert converted["kind"] == "hub" and verdicts[ids[4]] == "off topic", verdicts
assert all(verdicts[i] == "on topic" for i in ids[:4]), verdicts
assert ids[1] in [x["id"] for x in converted["docs"][0]["topic"]["closest"]]  # the first paper is compared with later ones too
assert c.delete(f"/api/projects/{conv}").status_code == 200

builtin = Path(bundled_skills_dir) / "example"
builtin.mkdir()
(builtin / "SKILL.md").write_text("---\nname: example\ndescription: Built-in example\n---\nExample instructions.")
assert c.get("/api/skills").json() == [{"name": "example", "description": "Built-in example", "bundled": True}]
assert c.delete("/api/skills/example").status_code == 409
assert install("---\nname: example\ndescription: Personal override\n---\nMy instructions.").status_code == 409
assert install("---\nname: example\ndescription: Personal override\n---\nMy instructions.", replace=True).status_code == 200
assert chat.load_skills()["example"]["body"] == "My instructions."
assert c.delete("/api/skills/example").status_code == 200
assert chat.load_skills()["example"]["body"] == "Example instructions."

# --- .env loading: comments, quotes, BOM and blanks handled; real environment variables win
env = Path(tempfile.mkdtemp()) / ".env"
env.write_text("\ufeffT_A=1\n# T_B=2\nT_C='x y'  # note\nT_D=\nT_E=new\n", encoding="utf-8")
os.environ["T_E"] = "old"
chat.load_env(env)
assert [os.environ.get(k) for k in ("T_A", "T_B", "T_C", "T_D", "T_E")] == ["1", None, "x y", None, "old"]
print("ok")
