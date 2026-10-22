"""Run: python test_chat.py  (no Ollama or tunnel needed; the HTTP call is faked)."""
import io
import json
import os
import tempfile
from pathlib import Path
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
assert b["embedded"] and "warning" not in b and "scanned" in blank["warning"]
assert upload(pid, "fake.pdf", b"not a pdf").status_code == 400
with mock.patch("chat.embed", side_effect=OSError("model not found")):
    kw = upload(pid, "kw.pdf", pdf("Keyword only GPS doc")).json()
assert not kw["embedded"] and "ollama pull" in kw["warning"]
assert [p["name"] for p in c.get("/api/projects").json()] == ["Thesis"] and c.get("/api/projects").json()[0]["docs"] == 4

# retrieval: the Jakarta page ranks first, by keywords and by embedding
pdir = chat.project_dir(pid)
with mock.patch("chat.urllib.request.urlopen", fake_urlopen):
    top = chat.retrieve(pdir, "How many GPS pings were collected in Jakarta?")
assert (top[0]["name"], top[0]["page"]) == ("gps.pdf", 2) and len(top) <= chat.TOP_K, top
with mock.patch("chat.embed", side_effect=OSError("tunnel down")):  # keyword fallback still answers
    assert chat.retrieve(pdir, "Jakarta pings")[0]["name"] == "gps.pdf"
assert chat.bm25(["gps"], [["gps", "gps"], ["street"]])[1] == 0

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
saved = c.get(f"/api/chats/{qid}").json()
assert saved["project"] == pid and len(saved["messages"][0]["evidence"]) > 0
assert [x["project"] for x in c.get("/api/chats").json() if x["id"] == qid] == [pid]

# a bogus project id in a new chat is ignored, not used as a path
with mock.patch("chat.urllib.request.urlopen", fake_urlopen):
    json_post(f"/api/chats/{uuid.uuid4()}/send", {"text": "hi", "project": "../../etc"}).getvalue()
assert "evidence" not in sent[-1]["messages"][-1]["content"] and "<evidence>" not in last_prompt()

r = c.get(f"/api/projects/{pid}/docs/{b['id']}")
assert r["Content-Type"] == "application/pdf" and b"".join(r.streaming_content).startswith(b"%PDF")
assert c.delete(f"/api/projects/{pid}/docs/{b['id']}").status_code == 200
assert not list(pdir.glob(f"{b['id']}.*")) and len(c.get(f"/api/projects/{pid}").json()["docs"]) == 3
assert c.delete(f"/api/projects/{pid}").status_code == 200 and not pdir.exists()
assert c.get(f"/api/chats/{qid}").status_code == 200  # the project's chats are kept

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
