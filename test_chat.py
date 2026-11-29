"""Run: python test_chat.py  (no Ollama or tunnel needed; the HTTP call is faked)."""
import io
import json
import os
import tempfile
import time
from pathlib import Path
import urllib.error
from unittest import mock

os.environ["DATA_DIR"] = tempfile.mkdtemp()
os.environ["CHAT_DIR"] = tempfile.mkdtemp()
os.environ["SKILLS_DIR"] = skills_dir = tempfile.mkdtemp()
os.environ["BUNDLED_SKILLS_DIR"] = bundled_skills_dir = tempfile.mkdtemp()
os.environ["PROJECT_DIR"] = tempfile.mkdtemp()
os.environ["WRITING_DIR"] = tempfile.mkdtemp()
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
    offered = [t["function"]["name"] for t in payload.get("tools", [])]
    if "load_skill" in offered and payload["messages"][-1]["role"] == "user":  # model decides to load a skill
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

# second turn carries history, without the display-only thinking; no skills -> only the options prompt, no tools
assert sent[1]["messages"] == [
    {"role": "system", "content": chat.OPTIONS_PROMPT},
    {"role": "user", "content": "what is\nthis?", "images": ["aW1n"]},
    {"role": "assistant", "content": "a cat"},
    {"role": "user", "content": "and now?"},
], sent[1]["messages"]
assert sent[0]["think"] == chat.THINK and "tools" not in sent[0]

assert c.get("/api/chats").json() == [{"id": cid, "title": "what is this?", "notesLock": None, "category": "misc", "summary": False, "project": None,
                                       "ephemeral": False, "near_limit": False}]
# the Compact button turns on near the context window, and compacting turns it off again
big = [{"role": "user", "content": "x" * (chat.COMPACT_AT * 4 + 4)}]
assert chat.context_tokens(big) > chat.COMPACT_AT
assert chat.context_tokens([*big, {"role": "compact", "content": "short"}]) < chat.COMPACT_AT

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
for name in chat.ICON_NAMES:
    response = c.get(f"/icons/{name}.svg")
    assert response["Content-Type"] == "image/svg+xml" and response.content.startswith(b"<svg"), name
assert c.get("/icons/unknown.svg").status_code == 404
# compact: the summary replaces the history in what the model sees, but the stored messages stay
compact_url = f"/api/chats/{cid}/compact"
asked = []


def compacting(req, timeout):
    payload = json.loads(req.data)
    if payload.get("stream") is False:
        asked.append(payload["messages"])
        return ndjson({"message": {"content": "User asked about a cat."}})
    return fake_urlopen(req, timeout)


with mock.patch("chat.urllib.request.urlopen", fake_urlopen):
    assert c.post(compact_url, {}, content_type="application/json").status_code == 502  # model unreachable
assert c.get(f"/api/chats/{cid}").json()["messages"][-1]["role"] != "compact"
with mock.patch("chat.urllib.request.urlopen", compacting):
    assert c.post(compact_url, {"focus": "the cat"}, content_type="application/json").json() == {"summary": "User asked about a cat."}
    assert c.post(compact_url, {}, content_type="application/json").status_code == 400  # nothing new
assert "the cat" in asked[0][0]["content"] and "user:" in asked[0][1]["content"]
stored = c.get(f"/api/chats/{cid}").json()["messages"]
assert stored[-1]["role"] == "compact" and len(stored) > 2
sent.clear()
with mock.patch("chat.urllib.request.urlopen", fake_urlopen):
    post("and now?").getvalue()
assert sent[-1]["messages"][1]["content"].startswith(chat.COMPACT_NOTE) and len(sent[-1]["messages"]) == 3, sent[-1]["messages"]
assert c.delete(f"/api/chats/{cid}").status_code == 200 and c.get("/api/chats").json() == []

# --- skills
(Path(skills_dir) / "demo").mkdir()
(Path(skills_dir) / "demo" / "SKILL.md").write_text("---\nname: demo\ndescription: 'Demo: a test skill'\n---\nAlways answer in haiku.\n")
assert c.get("/api/skills").json() == [{"name": "demo", "description": "Demo: a test skill", "triggers": "", "bundled": False, "group": None}]

sent.clear()
with mock.patch("chat.urllib.request.urlopen", fake_urlopen):
    out = post("describe a cat").getvalue()  # model calls load_skill itself
assert b'{"skill": "demo"}' in out
assert "| demo | its description matches the request | Demo: a test skill |" in sent[0]["messages"][0]["content"]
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
assert sent[0]["messages"][-1]["content"] == '\n\n<file name="notes.md">\n# GPS\nfeb\n</file>', sent[0]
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
    assert s["summary"] and s["category"] == "work" and s["title"] == "Work summary · all time"
    assert s["messages"][0]["files"][0]["name"] == "work-history.md" and s["messages"][1]["content"] == "a cat"

    summarise(str(uuid.uuid4()), **{"category": "work", "from": 1_600_000_000, "to": time.time() + 60}).getvalue()
    p = last_prompt()
    assert "ship it" in p and "user: plan sprint" not in p and "## Chat: Work summary" not in p, p  # old messages and past summaries excluded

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


def wait_job(jid):
    """A background job (chat.start_job) once it has ended."""
    for _ in range(3000):
        if chat.JOBS[jid]["status"] != "running":
            return chat.JOBS[jid]
        time.sleep(0.01)
    raise AssertionError(f"job {jid} still running")


class Finished:
    """A response whose work ran in a background job, waited for: the job's result with 200, or its error with 500."""

    def __init__(self, r):
        self.status_code, self.body = r.status_code, r.json()
        if r.status_code == 202:
            job = wait_job((self.body.get("job") or self.body)["id"])
            self.status_code, self.body = (200, job["result"]) if job["status"] == "done" else (500, {"error": job["error"]})

    def json(self):
        return self.body


def upload(pid, name, data):  # processing runs in a job; mocks stay active while it is awaited here
    return Finished(c.post(f"/api/projects/{pid}/docs", {"pdf": SimpleUploadedFile(name, data, content_type="application/pdf")}))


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
papers = [x for x in c.get("/api/library").json() if x["kind"] == "papers"]
assert {x["name"] for x in papers} >= {"streetview.pdf", "gps.pdf"} and all(x["project"] == pid and x["title"] == "Thesis" for x in papers), papers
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
- **Contribution type:** Empirical finding, method.
- **Research design:** observational
- **Article type:** research article

## Abstract
We study walking.

## Method
Negative binomial regression.

## Conclusions
- 27% more evening walking (p. 3).
- Strongest in residential areas (p. 3).

## Limitations
- Data from one city only (p. 4).

## Future work
- Not stated by the authors.
"""


shutil.copytree(chat.HERE / "skills" / "research" / "paper-overview", Path(bundled_skills_dir) / "paper-overview")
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
    "contribution_type": ["empirical finding", "method"], "research_design": ["observational"],  # lower-case, no full stop
    "article_type": ["research article"],
    "abstract": "We study walking.", "method": "Negative binomial regression.",
    "conclusions": ["27% more evening walking (p. 3).", "Strongest in residential areas (p. 3)."],
    "limitations": ["Data from one city only (p. 4)."], "future_work": []}  # [] = the authors state none
# older overviews have no Year line (taken from Published); "**Key**:" style, "(suggested)" and "not stated" handled
old = chat.parse_overview("## Meta information\n* **Title**: Old paper\n- **Published:** Spring 2019\n"
                          "- **Keywords:** a, b (suggested)\n\n## Abstract\nNo abstract.\n\n## Method\nnot in the text\n\n"
                          "## Conclusions\n* One finding (p. 2)")
assert old == {"title": "Old paper", "published": "Spring 2019", "year": 2019, "keywords": ["a", "b"], "keywords_suggested": True,
               "contribution_type": None, "research_design": None, "article_type": None,
               "abstract": None, "method": None, "conclusions": ["One finding (p. 2)"],
               "limitations": None, "future_work": None}, old  # None = written before these sections existed
assert chat.parse_overview("## Meta information\n- **Year:** not stated\n- **Published:** not stated")["year"] is None
with mock.patch("chat.urllib.request.urlopen", fake_urlopen):  # no usable reply: the upload still succeeds, with a warning
    failed = upload(pid, "x3.pdf", pdf("Another paper")).json()
assert "overview" not in failed and "No paper overview" in failed["warning"]
# rewriting an overview with the current skill: replaced on success, kept when the model fails or now says it's no paper
rewrite = lambda: c.post(f"/api/projects/{pid}/docs/{paper['id']}/overview")
replying = lambda text: lambda req, timeout: (fake_urlopen(req, timeout) if req.full_url.endswith("/api/embed")
                                              else ndjson({"message": {"content": text}}))
with mock.patch("chat.urllib.request.urlopen", replying(OVERVIEW.replace("27%", "28%"))):
    assert "28% more" in rewrite().json()["overview"]
with mock.patch("chat.urllib.request.urlopen", replying("NOT_A_PAPER")):
    assert "28% more" in rewrite().json()["overview"]
with mock.patch("chat.urllib.request.urlopen", fake_urlopen):
    assert rewrite().status_code == 502
assert "28% more" in next(d for d in c.get(f"/api/projects/{pid}").json()["docs"] if d["id"] == paper["id"])["overview"]
assert c.post(f"/api/projects/{pid}/docs/{uuid.uuid4()}/overview").status_code == 404
shutil.rmtree(Path(bundled_skills_dir) / "paper-overview")
assert rewrite().status_code == 400  # no skill to rewrite with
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
    assert hist[1]["content"] == "How many GPS pings in Jakarta?"  # older question: no stale evidence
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
assert "tools" not in sent[-1]  # not a project chat: no passages to search

# the model can fetch more passages: drop useless ones, search again, or read the page an overview bullet cites
with mock.patch("chat.urllib.request.urlopen", fake_urlopen):
    q = {"evidence": chat.retrieve(pdir, "street view imagery")[:2]}
    assert chat.search_more(pdir, q, {"paper": "gps.pdf", "page": "1"}) == "Added passages [3] to [3] to the evidence in the question."
    assert (q["evidence"][2]["name"], q["evidence"][2]["page"], q["evidence"][2]["text"]) == ("gps.pdf", 1, "Intro text.")
    note = chat.search_more(pdir, q, {"query": "GPS pings Jakarta", "drop": [1, "2", 9]})
assert note.startswith("Dropped [1][2]. Added passages [4] to [") and all(e["dropped"] for e in q["evidence"][:2]), note
assert ("gps.pdf", 2) in [(e["name"], e["page"]) for e in q["evidence"][3:]] and not any(e.get("dropped") for e in q["evidence"][2:])
n = len(q["evidence"])
assert chat.search_more(pdir, q, {"paper": "gps", "page": 2}) == "No new passages found." and len(q["evidence"]) == n
assert "No paper matches" in chat.search_more(pdir, q, {"paper": "nonexistent", "page": 1})
assert "Give a query" in chat.search_more(pdir, q, {})
with mock.patch("chat.MAX_EVIDENCE", 2):  # too many passages: drop some before searching again
    assert "drop the useless ones" in chat.search_more(pdir, q, {"query": "street"}) and len(q["evidence"]) == n


def searching_model(req, timeout):  # the model drops passage [1] and searches once, then answers
    payload = json.loads(req.data)
    if req.full_url.endswith("/api/embed") or payload.get("stream") is False:
        return fake_urlopen(req, timeout)
    sent.append(payload)
    if payload["messages"][-1]["role"] == "user":
        return ndjson({"message": {"content": "", "tool_calls": [
            {"function": {"name": "search_passages", "arguments": {"query": "Jakarta", "drop": [1]}}}]}})
    return ndjson({"message": {"content": "Found it [2]."}}, {"done": True})


sq = str(uuid.uuid4())
with mock.patch("chat.urllib.request.urlopen", searching_model):
    out = json_post(f"/api/chats/{sq}/send", {"text": "street view imagery", "project": pid}).getvalue()
events = [json.loads(line) for line in out.splitlines()]
searched = [e for e in events if "search" in e]  # the sources panel gets the updated evidence with the search
assert [e["search"] for e in searched] == ["Jakarta"] and searched[0]["evidence"][0]["dropped"], events
assert "search_passages" in [t["function"]["name"] for t in sent[-2]["tools"]] and sent[-1]["messages"][-1]["role"] == "tool"
question = c.get(f"/api/chats/{sq}").json()["messages"][0]
assert question["evidence"][0]["dropped"] and sent[-1]["messages"][-1]["content"].startswith("Dropped [1].")
grounded = sent[-1]["messages"][1]["content"]  # the next round's question no longer carries the dropped passage
assert question["evidence"][0]["text"] not in grounded and "\n[1] " not in grounded and "[2] " in grounded, grounded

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
    ups = [Finished(c.post(f"/api/projects/{hub}/docs", {"pdf": SimpleUploadedFile(n, data)})).json() for n, data in files]
    assert c.post(f"/api/projects/{hub}/docs", {"pdf": SimpleUploadedFile("x.docx", b"PK")}).status_code == 400
assert (ups[0]["name"], ups[0]["original_name"]) == ("a.pdf", "a.txt") and "topic" not in ups[0]  # first paper: nothing to compare
r = c.get(f"/api/projects/{hub}/docs/{ups[2]['id']}")
assert b"".join(r.streaming_content).startswith(b"%PDF") and r["Content-Disposition"] == 'inline; filename="c.pdf"'
assert "alert" not in (chat.project_dir(hub) / f"{ups[2]['id']}.json").read_text()  # scripts are not text
assert "verdict" not in ups[1]["topic"] and ups[1]["topic"]["closest"][0]["name"] == "a.pdf"  # one earlier paper: no baseline
assert ups[3]["topic"]["verdict"] == "on topic" and ups[4]["topic"]["verdict"] == "off topic", (ups[3]["topic"], ups[4]["topic"])
assert ups[4]["topic"]["fit"] < 0.2 < ups[3]["topic"]["fit"] and len(ups[4]["topic"]["closest"]) == 3
with mock.patch("chat.embed", side_effect=OSError("tunnel down")):  # the upload still works, with a warning
    late = Finished(c.post(f"/api/projects/{hub}/docs", {"pdf": SimpleUploadedFile("f.txt", b"street view")})).json()
assert "topic" not in late and "No topic check" in late["warning"]
# adding papers from the Library copies their processed files; only the new hub's topic check runs, no chat model call
hub2 = json_post("/api/projects", {"name": "Review B", "kind": "hub"}).json()["id"]
copy = lambda d, src=hub: Finished(json_post(f"/api/projects/{hub2}/docs/copy", {"project": src, "doc": d["id"]}))
chats_before = len(sent)
with mock.patch("chat.urllib.request.urlopen", fake_urlopen):
    first, off, retried = copy(ups[0]).json(), copy(ups[4]).json(), copy(late).json()
assert len(sent) == chats_before
src, dst = chat.project_dir(hub), chat.project_dir(hub2)
assert first["id"] != ups[0]["id"] and first["name"] == "a.pdf" and "topic" not in first  # first paper: nothing to compare
for suffix in (".pdf", ".json", ".npy"):
    assert (src / f"{ups[0]['id']}{suffix}").read_bytes() == (dst / f"{first['id']}{suffix}").read_bytes()
assert off["topic"]["closest"][0]["name"] == "a.pdf" and off["topic"] != ups[4]["topic"]  # checked against Review B
assert "No topic check" not in retried["warning"] and retried["topic"]  # the old hub's failed check doesn't follow
assert retried["warning"].startswith("Keyword search only") and not (dst / f"{retried['id']}.npy").exists()
assert {(it["project"], it["doc"]) for it in c.get("/api/library").json() if it["kind"] == "papers"} >= {(hub2, first["id"])}
assert json_post(f"/api/projects/{hub2}/docs/copy", {"project": hub2, "doc": first["id"]}).status_code == 400
assert json_post(f"/api/projects/{hub2}/docs/copy", {"project": "nope", "doc": first["id"]}).status_code == 400
assert json_post(f"/api/projects/{hub2}/docs/copy", {"project": hub, "doc": "../project"}).status_code == 404
assert all(os.path.samefile(src / f"{ups[0]['id']}{s}", dst / f"{first['id']}{s}") for s in (".pdf", ".json", ".npy"))
# uploading a PDF that is already indexed anywhere reuses that work: only the topic check embeds anything
embeds = []
real_embed = chat.embed
with mock.patch("chat.urllib.request.urlopen", fake_urlopen), mock.patch("chat.embed", lambda t: embeds.append(t) or real_embed(t)), \
        mock.patch("chat.suggest_name", side_effect=AssertionError("renamed again")), \
        mock.patch("chat.paper_overview", side_effect=AssertionError("overview again")):
    again = upload(hub2, "copy-of-d.pdf", files[3][1]).json()
assert again["name"] == ups[3]["name"] and again["topic"] and len(embeds) == 1 and len(embeds[0]) == 4  # 3 hub papers + it
assert os.path.samefile(src / f"{ups[3]['id']}.pdf", dst / f"{again['id']}.pdf")
# a copy whose embedding failed is no source: the PDF is processed again, so the outage is repaired
broken = pdf("gps pings recorded once while the embedder was down")
with mock.patch("chat.urllib.request.urlopen", fake_urlopen), mock.patch("chat.embed", side_effect=OSError("down")):
    assert not upload(hub, "broken.pdf", broken).json()["embedded"]
with mock.patch("chat.urllib.request.urlopen", fake_urlopen):
    assert upload(hub2, "broken.pdf", broken).json()["embedded"]
assert c.delete(f"/api/projects/{hub2}/docs/{first['id']}").status_code == 200 and (src / f"{ups[0]['id']}.pdf").exists()
assert c.delete(f"/api/projects/{hub2}").status_code == 200
assert c.delete(f"/api/projects/{hub}").status_code == 200

# converting a project into a hub checks every existing paper against all the others; nothing changes if that fails
conv = json_post("/api/projects", {"name": "Plain"}).json()["id"]
texts = ["street view graph", "street view view graph", "graph street view", "street street view graph", "gps pings jakarta pings"]
with mock.patch("chat.urllib.request.urlopen", fake_urlopen):
    ids = [Finished(c.post(f"/api/projects/{conv}/docs", {"pdf": SimpleUploadedFile(f"p{i}.txt", t.encode())})).json()["id"]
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

# sub-themes: papers grouped by meaning, as many groups as give the best silhouette, each named by the chat model
v = chat.np.array([[1, .1], [1, .2], [.9, .1], [1, 0], [.1, 1], [0, 1], [.2, .9], [.1, .9]])
assert sorted(map(sorted, chat.sub_themes(v / chat.np.linalg.norm(v, axis=1, keepdims=True)))) == [[0, 1, 2, 3], [4, 5, 6, 7]]
themes_url = f"/api/projects/{conv}/themes"
assert c.post(f"/api/projects/{uuid.uuid4()}/themes").status_code == 404
with mock.patch("chat.urllib.request.urlopen", fake_urlopen):  # no one-shot model to name the groups: nothing is saved
    assert c.post(themes_url).status_code == 502 and "themes" not in c.get(f"/api/projects/{conv}").json()
assert c.get(f"/api/projects/{conv}/topic-graph").status_code == 404  # no topics yet
namer = lambda req, timeout: (ndjson({"message": {"content": "**1. Street view graphs**: all map streets.\n2) GPS: pings."}})
                              if req.full_url.endswith("/api/chat") else fake_urlopen(req, timeout))
with mock.patch("chat.urllib.request.urlopen", namer):
    themes = c.post(themes_url).json()["themes"]
assert themes == [{"name": "Street view graphs", "summary": "all map streets.", "docs": ids[:4]},
                  {"name": "GPS", "summary": "pings.", "docs": ids[4:]}], themes
assert c.get(f"/api/projects/{conv}").json()["themes"] == themes
assert c.get(f"/api/projects/{conv}").json()["topics"] == {}  # these papers have no overviews, so no keywords

# project chats can read every paper's overview at once, grouped by sub-theme, for questions about the whole collection
cdir = chat.project_dir(conv)
meta = json.loads((cdir / "project.json").read_text(encoding="utf-8"))
for d in meta["docs"][3:]:
    d["overview"] = OVERVIEW
meta["docs"][4]["overview"] = OVERVIEW.split("\n\n## Limitations")[0]  # written before these sections existed
meta["themes"] = themes[:1]  # p4 joined after the sub-themes were found
chat.save(cdir / "project.json", meta)
digest = chat.paper_digest(cdir)
assert "2 papers" in digest and "3 other documents have no overview" in digest, digest
assert "## Sub-theme: Street view graphs\nall map streets.\n\n### p3\nTitle: Safety and walking (2023)" in digest, digest
assert "\nContribution: empirical finding, method · Design: observational · Article type: research article\nMethod:" in digest
assert "Limitations stated by the authors:\n- Data from one city only (p. 4).\nFuture work proposed by the authors: none stated" in digest
assert digest.endswith("Limitations stated by the authors: not extracted for this paper\nFuture work proposed by the authors: not extracted for this paper"), digest
assert "## Not in a sub-theme yet\n\n### p4" in digest and "- 27% more evening walking (p. 3)." in digest and "We study walking" not in digest


def papers_model(req, timeout):  # the model reads the overviews once, then answers
    payload = json.loads(req.data)
    if req.full_url.endswith("/api/embed") or payload.get("stream") is False:
        return fake_urlopen(req, timeout)
    sent.append(payload)
    if payload["messages"][-1]["role"] == "user":
        return ndjson({"message": {"content": "", "tool_calls": [{"function": {"name": "paper_overviews", "arguments": {}}}]}})
    return ndjson({"message": {"content": "Gaps."}}, {"done": True})


pq = str(uuid.uuid4())
with mock.patch("chat.urllib.request.urlopen", papers_model):
    out = json_post(f"/api/chats/{pq}/send", {"text": "What are the gaps?", "project": conv}).getvalue()
assert b'{"papers": true}' in out and "paper_overviews" in [t["function"]["name"] for t in sent[-2]["tools"]]
assert sent[-1]["messages"][-1] == {"role": "tool", "content": digest, "tool_name": "paper_overviews"}, sent[-1]["messages"][-1]
assert [m.get("papers") for m in c.get(f"/api/chats/{pq}").json()["messages"]] == [None, None, True, None]
with mock.patch("chat.urllib.request.urlopen", papers_model):  # ticked PDFs limit the overviews too
    json_post(f"/api/chats/{pq}/send", {"text": "And these?", "docs": [{"id": ids[4], "name": "p4.pdf"}]}).getvalue()
ticked = sent[-1]["messages"][-1]["content"]
assert "the 1 papers" in ticked and "### p4" in ticked and "### p3" not in ticked and "other documents" not in ticked, ticked
for name in ("research-gaps", "conflicting-findings", "related-work-draft"):  # the bundled review skills read the overviews
    meta, body = chat.parse_skill((chat.HERE / "skills" / "research" / name / "SKILL.md").read_text(encoding="utf-8"))
    assert meta["name"] == name and meta["description"] and body.startswith("First call paper_overviews"), name

# topics: the chat model maps each paper's keywords onto shared topics, whatever case or markdown it replies in
docs = [{"id": "x", "overview": OVERVIEW}, {"id": "z"},
        {"id": "y", "overview": OVERVIEW.replace("perceived safety; walking", "Feeling safe; pedestrians")}]
reply = "perceived safety => Perceived safety\n- Feeling safe => perceived safety\n**pedestrians** => Walking.\nwalking => Walking\n"
with mock.patch("chat.ask", return_value=reply) as asked_topics:
    coded = chat.code_topics(docs)
assert coded == {"x": ["Perceived safety", "Singapore", "Walking"], "y": ["Perceived safety", "Singapore", "Walking"]}, coded
assert asked_topics.call_args[0][1] == "- perceived safety, walking, Singapore\n- Feeling safe, pedestrians, Singapore"
with mock.patch("chat.ask") as asked_topics:  # no keywords: no model call
    assert chat.code_topics([{"id": "z"}]) == {} and not asked_topics.called

# the topic graph: hub -> sub-themes -> papers -> topics shared by two or more grouped papers, drawn by graphify's viewer
meta = json.loads((cdir / "project.json").read_text(encoding="utf-8"))  # the second sub-theme is still left out
meta["topics"] = {ids[2]: ["Perceived safety", "Walking"], ids[3]: ["Perceived safety", "Walking", "Singapore"],
                  ids[4]: ["Perceived safety"]}
G, communities, labels = chat.topic_graph(meta)
assert sorted(G.neighbors("topic Perceived safety")) == sorted(ids[2:4])  # p4 isn't in a sub-theme yet
assert sorted(G.neighbors("theme 0")) == sorted(["hub", *ids[:4]]) and G.nodes[ids[0]]["source_file"] == "p0.pdf"
meta["themes"] = themes
chat.save(cdir / "project.json", meta)
G, communities, labels = chat.topic_graph(meta)
assert "topic Singapore" not in G and labels[0] == "Street view graphs" and labels[-1] == "Plain"
assert communities[0][-1] == "topic Walking" and communities[-2] == ["topic Perceived safety"]  # spans both sub-themes
assert c.get(f"/api/projects/{uuid.uuid4()}/topic-graph").status_code == 404
page = c.get(f"/api/projects/{conv}/topic-graph")
html = b"".join(page.streaming_content).decode()
assert page["Content-Security-Policy"] == "sandbox allow-scripts" and "Perceived safety" in html and "Street view graphs" in html
assert "Singapore" not in html  # a topic of one paper connects nothing
assert c.delete(f"/api/projects/{conv}").status_code == 200

builtin = Path(bundled_skills_dir) / "example"
builtin.mkdir()
(builtin / "SKILL.md").write_text("---\nname: example\ndescription: Built-in example\n---\nExample instructions.")
assert c.get("/api/skills").json() == [{"name": "example", "description": "Built-in example", "triggers": "", "bundled": True, "group": None}]
assert c.delete("/api/skills/example").status_code == 409
assert install("---\nname: example\ndescription: Personal override\n---\nMy instructions.").status_code == 409
assert install("---\nname: example\ndescription: Personal override\n---\nMy instructions.", replace=True).status_code == 200
assert chat.load_skills()["example"]["body"] == "My instructions."
assert c.delete("/api/skills/example").status_code == 200
assert chat.load_skills()["example"]["body"] == "Example instructions."

# skills can sit in a group folder, skills/<group>/<name>/; names and /commands stay flat
(Path(bundled_skills_dir) / "writing" / "outline").mkdir(parents=True)
(Path(bundled_skills_dir) / "writing" / "outline" / "SKILL.md").write_text("---\nname: outline\ndescription: Outline\n---\nOutline it.")
assert {"name": "outline", "description": "Outline", "triggers": "", "bundled": True, "group": "writing"} in c.get("/api/skills").json()
assert c.delete("/api/skills/outline").status_code == 409  # still built in
assert install("---\nname: outline\ndescription: Mine\n---\nMy outline.", replace=True).status_code == 200
assert chat.load_skills()["outline"] | {"dir": None} == {"description": "Mine", "triggers": "", "body": "My outline.", "dir": None,
                                                       "bundled": False, "group": "writing"}  # a personal override keeps its group
assert c.delete("/api/skills/outline").status_code == 200 and chat.load_skills()["outline"]["bundled"]
shutil.rmtree(Path(bundled_skills_dir) / "writing")
with mock.patch("chat.BUNDLED_SKILLS_DIR", chat.HERE / "skills"):  # the repository's own skills: research and writing
    assert {n: s["group"] for n, s in chat.load_skills().items() if s["bundled"]} == dict.fromkeys(
        ("conflicting-findings", "paper-overview", "paper-summary", "related-work-draft", "research-gaps"), "research"
    ) | dict.fromkeys(("write-in-my-style", "writing-style-profile"), "writing")
    assert (chat.HERE / "skills" / "CATALOG.md").read_text(encoding="utf-8") == chat.catalog_text(), \
        "skills/CATALOG.md is out of date: run python chat.py catalog"

# --- writing library: the user's own writing in, one style profile out; write-in-my-style gets the profile when loaded
import zipfile
from django.core.files.uploadedfile import SimpleUploadedFile as File

shutil.copytree(chat.HERE / "skills" / "writing", Path(bundled_skills_dir) / "writing")  # the shipped writing skills
docx = io.BytesIO()
with zipfile.ZipFile(docx, "w") as z:
    z.writestr("word/document.xml", "<w:document><w:body><w:p><w:r><w:t>We argue &amp; show.</w:t></w:r></w:p>"
                                    "<w:p><w:t>Second para.</w:t></w:p></w:body></w:document>")
assert chat.writing_text("thesis.docx", docx.getvalue()) == "We argue & show.\nSecond para.\n"
profiled = []


def profiler(instructions, text, schema=None):
    assert instructions == chat.load_skills()["writing-style-profile"]["body"]
    profiled.append(text)
    return "## Overview\nTerse, hedged prose.\n"


with mock.patch("chat.ask", profiler):
    r = c.post("/api/writing", {"file": [File("essay.txt", b"I write short sentences. Mostly."), File("thesis.docx", docx.getvalue())]})
    assert r.status_code == 202 and r.json()["job"]["status"] == "running" and len(r.json()["samples"]) == 2  # saved at once
    lib = Finished(r).json()
assert [(s["name"], s["words"]) for s in lib["samples"]] == [("essay.txt", 5), ("thesis.docx", 6)] and lib["style"] == "## Overview\nTerse, hedged prose."
assert len(profiled) == 1 and '<sample name="essay.txt">\nI write short sentences.' in profiled[0] and "We argue & show." in profiled[0]
assert c.post("/api/writing", {"file": File("x.exe", b"MZ")}).status_code == 400
assert c.post("/api/writing", {"file": File("blank.txt", b"  ")}).status_code == 400
assert c.post("/api/writing", {"file": File("broken.docx", b"not a zip")}).status_code == 400
assert len(c.get("/api/writing").json()["samples"]) == 2  # failed uploads add nothing

sent.clear()
with mock.patch("chat.urllib.request.urlopen", fake_urlopen):
    post("/write-in-my-style draft my introduction").getvalue()
loaded = sent[0]["messages"][-1]
assert loaded["tool_name"] == "load_skill" and "<writing_style>\n## Overview\nTerse, hedged prose.\n</writing_style>" in loaded["content"]
# the catalog in the system prompt: chat skills with their triggers; automatic skills are neither listed nor loadable
catalog = sent[0]["messages"][0]["content"]
assert "| write-in-my-style | Any drafting" in catalog and "writing-style-profile" not in catalog and "### writing" in catalog
assert "writing-style-profile" not in sent[0]["tools"][0]["function"]["parameters"]["properties"]["name"]["enum"]
sent.clear()
with mock.patch("chat.urllib.request.urlopen", fake_urlopen):  # AI data boundary: a chat that never loads write-in-my-style
    c.post("/api/chats/7c9e6679-7425-40de-944b-e07fc1f90ae8/send", {"text": "what is a cat?"}, content_type="application/json").getvalue()
assert sent and not any("hedged prose" in json.dumps(p) or "short sentences" in json.dumps(p) for p in sent)
assert profiled[0].count("<sample name=") == 2  # the profile prompt holds the samples and nothing else from DATA_DIR

# model down: the sample still goes, the old profile stays, the job fails with the reason, and Retry runs it again
with mock.patch("chat.ask", side_effect=OSError("down")):
    r = c.delete(f"/api/writing/{lib['samples'][0]['id']}")
    failed = wait_job(r.json()["job"]["id"])
lib = c.get("/api/writing").json()
assert failed["status"] == "failed" and failed["error"] == "down" and [s["name"] for s in lib["samples"]] == ["thesis.docx"]
assert lib["style"] == "## Overview\nTerse, hedged prose."
with mock.patch("chat.ask", profiler):
    r = c.post(f"/api/jobs/{failed['id']}/retry")
    assert r.status_code == 202 and Finished(r).json()["style"] and '<sample name="essay.txt">' not in profiled[-1]
assert c.post(f"/api/jobs/{r.json()['id']}/retry").status_code == 409  # only failed or cancelled jobs run again

# no lock while the model works: a slow profile job doesn't hold up adding a sample, and its stale profile is dropped;
# cancelling takes effect after the running model call, which is then discarded
release, started = threading.Event(), threading.Event()


def slow(instructions, text, schema=None):
    started.set()
    release.wait(5)
    return "## Overview\nStale."


with mock.patch("chat.ask", slow):
    first = c.post("/api/writing/style").json()["job"]
    assert started.wait(5)
    t0 = time.time()
    r = c.post("/api/writing", {"file": File("note.md", b"Short note.")})
    assert r.status_code == 202 and time.time() - t0 < 2  # not blocked by the running job
    second = r.json()["job"]
    assert c.delete(f"/api/jobs/{second['id']}").json()["cancelling"] is True
    release.set()
    assert wait_job(first["id"])["status"] == "done" and wait_job(second["id"])["status"] == "cancelled"
assert "Stale" not in (c.get("/api/writing").json()["style"] or "")  # the first job saw the samples change: dropped
assert c.get(f"/api/jobs/{first['id']}").json()["status"] == "done" and c.get(f"/api/jobs/{cid}").status_code == 404
for s in c.get("/api/writing").json()["samples"]:
    lib = Finished(c.delete(f"/api/writing/{s['id']}")).json()
assert lib["samples"] == [] and lib["style"] is None and lib["style_updated"] is None  # no samples: no profile, no model call
assert c.delete(f"/api/writing/{cid}").status_code == 404
sent.clear()
with mock.patch("chat.urllib.request.urlopen", fake_urlopen):
    post("/write-in-my-style draft my introduction").getvalue()
assert chat.NO_STYLE in sent[0]["messages"][-1]["content"]
shutil.rmtree(Path(bundled_skills_dir) / "writing")

# --- request validation: a JSON body that isn't an object, or has the wrong shapes, is a 400 with a message, never a 500
from django.test import override_settings

vid = json_post("/api/projects", {"name": "Validation"}).json()["id"]
for method, route in [("post", "/api/projects"), ("post", "/api/skills"), ("post", f"/api/chats/{cid}/send"),
                      ("patch", f"/api/chats/{cid}"), ("post", f"/api/chats/{cid}/summary"), ("patch", f"/api/projects/{vid}")]:
    for bad in ("[1, 2]", '"text"', "{", "\xff"):
        r = getattr(c, method)(route, bad, content_type="application/json")
        assert r.status_code == 400 and r.json()["error"] == "Send a JSON object.", (method, route, bad, r.status_code)
for shape in ({"text": 5}, {"images": "aW1n"}, {"images": [1]}, {"files": [1]}, {"files": [{"name": "a"}]}, {"docs": [{"id": 1, "name": "x"}]}):
    r = json_post(f"/api/chats/{cid}/send", shape)
    assert r.status_code == 400 and "images as base64 strings" in r.json()["error"], shape
assert json_post(f"/api/chats/{cid}/summary", {"category": "work", "chats": 5}).status_code == 400
assert json_post(f"/api/chats/{cid}/summary", {"category": "work", "from": "yesterday"}).status_code == 400
with override_settings(DATA_UPLOAD_MAX_MEMORY_SIZE=100):  # the JSON body limit answers in JSON too
    r = json_post(f"/api/chats/{cid}/send", {"text": "x" * 200})
assert r.status_code == 413 and "too large" in r.json()["error"]

# upload limits: each file, the whole request (before it is read), and a .docx or .epub unpacked (zip bombs)
with mock.patch("chat.MAX_FILE_BYTES", 1000):
    r = upload(vid, "big.pdf", pdf("x" * 3000))
    assert r.status_code == 413 and "larger than" in r.json()["error"], r.content
    assert c.post("/api/writing", {"file": File("big.txt", b"x" * 1001)}).status_code == 413
with mock.patch("chat.MAX_REQUEST_BYTES", 1000):
    r = c.post("/api/writing", {"file": [File("a.txt", b"x" * 600), File("b.txt", b"y" * 600)]})
    assert r.status_code == 413 and "at a time" in r.json()["error"]
bomb = io.BytesIO()
with zipfile.ZipFile(bomb, "w", zipfile.ZIP_DEFLATED) as z:
    z.writestr("word/document.xml", "<w:p>" + "a" * 50000 + "</w:p>")  # ~50 kB unpacked, a few hundred bytes packed
with mock.patch("chat.MAX_UNZIPPED_BYTES", 10000):
    r = c.post("/api/writing", {"file": File("bomb.docx", bomb.getvalue())})
    assert r.status_code == 413 and "unpacks to more than" in r.json()["error"], r.content
    assert upload(vid, "bomb.epub", bomb.getvalue()).status_code == 413
assert c.post("/api/writing", {"file": File("fake.docx", b"not a zip")}).status_code == 400
assert c.get("/api/writing").json()["samples"] == [] and c.get(f"/api/projects/{vid}").json()["docs"] == []  # nothing kept
assert c.delete(f"/api/projects/{vid}").status_code == 200

# --- context budget: input too big for the context window is condensed in stages (compact, weekly to-do briefing),
# and every model call fits the window with room for the reply
sizes = []


def condense(instructions, text, schema=None):
    sizes.append(len(instructions.encode()) + len(text.encode()))
    return "short"


with mock.patch("chat.CONTEXT_TOKENS", 3000), mock.patch("chat.ask", condense):
    assert chat.fit_input("Final.", ["a", "b"], lambda xs, staged: " ".join(xs), "Part.", " ".join) == "a b" and not sizes
    out = chat.fit_input("Final.", ["x" * 400] * 30, lambda xs, staged: f"{staged}:" + "\n".join(xs), "Part.", "\n".join)
assert out == "True:" + "\n".join(["short"] * len(sizes)) and len(sizes) > 1, (out, sizes)
assert all(n <= (3000 - chat.OUTPUT_RESERVE) * 3 for n in sizes), sizes
assert chat.clip("研究ab", 4) == "研" and chat.clip("abc", 10) == "abc"  # never cuts a character in half

# --- .env loading: comments, quotes, BOM and blanks handled; real environment variables win
env = Path(tempfile.mkdtemp()) / ".env"
env.write_text("\ufeffT_A=1\n# T_B=2\nT_C='x y'  # note\nT_D=\nT_E=new\n", encoding="utf-8")
os.environ["T_E"] = "old"
chat.load_env(env)
assert [os.environ.get(k) for k in ("T_A", "T_B", "T_C", "T_D", "T_E")] == ["1", None, "x y", None, "old"]
print("ok")
