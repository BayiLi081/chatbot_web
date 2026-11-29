"""Run: python test_ai_settings.py. AI settings choose Ollama or an OpenAI-compatible API service (OpenAI, Azure OpenAI,
DeepSeek, another). No service is contacted: HTTP and the graph tool are faked."""
import io
import json
import os
import subprocess
import tempfile
import urllib.error
from pathlib import Path
from unittest import mock

os.environ["DATA_DIR"] = tempfile.mkdtemp()
os.environ["CHAT_DIR"] = tempfile.mkdtemp()
os.environ["PROJECT_DIR"] = tempfile.mkdtemp()
import chat
import django

django.setup()
from django.test import Client

c = Client(HTTP_HOST="127.0.0.1")
chat.ENV_FILE = Path(tempfile.mkdtemp()) / ".env"
chat.ENV_FILE.write_text("OLLAMA_MODEL=keep-me  # a setting\n", encoding="utf-8")
KEY = "sk-SECRET-KEY-123"
OLLAMA_FORM = {"ollamaUrl": "http://127.0.0.1:11435", "ollamaModel": "qwen3:32b", "think": "high", "embedModel": "nomic-embed-text"}
save = lambda **body: c.post("/api/settings/ai", json.dumps({**OLLAMA_FORM, **body}), content_type="application/json")

# Settings: validated, saved in the .env, the key never returned
assert c.get("/api/settings/ai").json()["provider"] == "ollama"
r = save(provider="openai", baseUrl="https://api.openai.com/v1/", model="gpt-5-mini", apiKey=KEY)
assert r.status_code == 200, r.content
assert r.json() == {"provider": "openai", "baseUrl": "https://api.openai.com/v1", "model": "gpt-5-mini", "apiKeySaved": True,
                    **OLLAMA_FORM}
assert KEY not in c.get("/api/settings/ai").content.decode() and KEY not in r.content.decode()
env = chat.ENV_FILE.read_text(encoding="utf-8")
assert f"AI_API_KEY={KEY}" in env and "AI_PROVIDER=openai" in env and "OLLAMA_THINK=high" in env and "OLLAMA_MODEL=qwen3:32b" in env
assert "keep-me" not in env  # replaced, not duplicated
for bad in ({"provider": "anthropic"}, {"provider": "openai", "baseUrl": "http://api.example.com/v1", "model": "m"},
            {"provider": "openai", "baseUrl": "https://x.com/v1", "model": "two words"},
            {"provider": "openai", "baseUrl": "https://x.com/v1", "model": "m", "apiKey": "a b"},
            {"provider": "openai", "baseUrl": "ftp://x.com", "model": "m"}, {"provider": "ollama", "think": "maybe"},
            {"provider": "ollama", "ollamaUrl": "127.0.0.1:11435"}):
    assert save(**bad).status_code == 400, bad
assert save(provider="custom", baseUrl="http://localhost:1234/v1", model="local").status_code == 200  # plain http on this PC only
assert c.get("/api/settings/ai").json()["apiKeySaved"] is False  # another address: the OpenAI key is forgotten
save(provider="openai", baseUrl="https://api.openai.com/v1", model="gpt-5-mini", apiKey=KEY)
assert save(provider="openai", baseUrl="https://api.openai.com/v1", model="gpt-5").json()["apiKeySaved"] is True  # same host
assert save(provider="deepseek", baseUrl="https://api.deepseek.com", model="deepseek-chat").json()["apiKeySaved"] is False
assert KEY not in chat.ENV_FILE.read_text(encoding="utf-8")
csrf = Client(HTTP_HOST="127.0.0.1", enforce_csrf_checks=True)
assert csrf.post("/api/settings/ai", json.dumps({"provider": "ollama"}), content_type="application/json").status_code == 403
print("AI settings: validation, .env storage, key never returned and forgotten on a new host, CSRF passed.")

# An API service: one-shot replies and streamed chats in the Chat Completions format
save(provider="azure", baseUrl="https://res.openai.azure.com/openai/v1", model="my-deployment", apiKey=KEY)
requests = []
sse = lambda *events: io.BytesIO(b"".join(b"data: " + json.dumps(e).encode() + b"\n\n" for e in events) + b"data: [DONE]\n\n")


def service(req, timeout):
    body = json.loads(req.data)
    requests.append((req.full_url, dict(req.header_items()), body))
    assert req.full_url == "https://res.openai.azure.com/openai/v1/chat/completions" and body["model"] == "my-deployment"
    if not body.get("stream"):  # one-shot: titles, the settings test
        return io.BytesIO(json.dumps({"choices": [{"message": {"content": "Greeting chat"}}]}).encode())
    if body["messages"][-1]["role"] == "user":  # first round: think, then call a skill, its arguments in pieces
        skill = body["tools"][0]["function"]["parameters"]["properties"]["name"]["enum"][0]
        return sse({"choices": [], "prompt_filter_results": []}, {"choices": [{"delta": {"reasoning_content": "plan "}}]},
                   {"choices": [{"delta": {"tool_calls": [{"index": 0, "id": "x", "type": "function",
                                                           "function": {"name": "load_skill", "arguments": ""}}]}}]},
                   {"choices": [{"delta": {"tool_calls": [{"index": 0, "function": {"arguments": '{"name": "'}}]}}]},
                   {"choices": [{"delta": {"tool_calls": [{"index": 0, "function": {"arguments": skill + '"}'}}]}}]})
    return sse({"choices": [{"delta": {"content": "Hello "}}]}, {"choices": [{"delta": {"content": "world"}}]})


with mock.patch("chat.urllib.request.urlopen", service), \
     mock.patch("chat.embed", side_effect=AssertionError("chat should not embed here")):
    assert chat.ask("Fill the form.", "text", {"type": "object"}) == "Greeting chat"
    url, headers, body = requests[-1]
    assert headers["Authorization"] == f"Bearer {KEY}" and body["response_format"] == {"type": "json_object"}
    assert '{"type": "object"}' in body["messages"][0]["content"] and "think" not in body and "format" not in body
    cid = "1b5e5f0e-1c2d-4e3f-8a9b-0c1d2e3f4a5b"
    r = c.post(f"/api/chats/{cid}/send", {"text": "hi", "images": ["iVBORw0KGgo="]}, content_type="application/json")
    lines = [json.loads(x) for x in b"".join(r.streaming_content).splitlines()]
streamed = [x for x in lines if "message" in x]
assert "".join(x["message"].get("content", "") for x in streamed) == "Hello world"
assert "".join(x["message"].get("thinking", "") for x in streamed) == "plan "
assert any("skill" in x for x in lines) and any(x.get("title") == "Greeting chat" for x in lines)
first, second = [b for _, _, b in requests if b.get("stream")]
assert first["messages"][1]["content"][1]["image_url"]["url"] == "data:image/png;base64,iVBORw0KGgo="
call, result = second["messages"][2], second["messages"][3]
assert call["tool_calls"][0]["function"]["name"] == "load_skill" and json.loads(call["tool_calls"][0]["function"]["arguments"])["name"]
assert result["role"] == "tool" and result["tool_call_id"] == call["tool_calls"][0]["id"]
saved = json.loads((chat.CHATS / f"{cid}.json").read_text())
assert [m["role"] for m in saved["messages"]] == ["user", "assistant", "tool", "assistant"] and saved["messages"][-1]["content"] == "Hello world"
print("API service: one-shot JSON replies, streamed text, reasoning, fragmented tool calls, images and titles passed.")

# Errors name the service, never the key; a stopped tool call still gets a result, and orphan results stay readable
denied = lambda req, timeout: (_ for _ in ()).throw(urllib.error.HTTPError(req.full_url, 401, "Unauthorized", {},
                                                                          io.BytesIO(b'{"error": {"message": "Incorrect API key"}}')))
with mock.patch("chat.urllib.request.urlopen", denied):
    out = b"".join(c.post(f"/api/chats/{cid}/send", {"text": "again"}, content_type="application/json").streaming_content).decode()
    test = c.post("/api/settings/ai/test")
assert "Azure OpenAI error 401: Incorrect API key" in out and KEY not in out  # the service's message, not its JSON
assert test.status_code == 502 and "Azure OpenAI error 401" in test.json()["error"]
with mock.patch("chat.AI_BASE_URL", ""):  # a hand-edited .env without an address: a clear error, not a broken stream
    out = b"".join(c.post(f"/api/chats/{cid}/send", {"text": "x"}, content_type="application/json").streaming_content).decode()
assert "no API address is set" in out
converted = chat.api_messages([{"role": "tool", "tool_name": "query_graph", "content": "facts"},
                               {"role": "assistant", "content": "", "tool_calls": [{"function": {"name": "load_skill", "arguments": {"name": "a"}}}]},
                               {"role": "user", "content": "next"}])
assert converted[0] == {"role": "user", "content": "[query_graph result]\nfacts"}
assert converted[2]["role"] == "tool" and converted[2]["tool_call_id"] == converted[1]["tool_calls"][0]["id"] and converted[3]["role"] == "user"
print("API service: errors, stopped tool calls and compacted history passed.")

# The knowledge graph follows the setting; Ollama comes back unchanged, the key unsent
runs = []
fake_run = lambda args, **kw: runs.append((args, kw["env"])) or subprocess.CompletedProcess(args, 0, "", "")
pdir = chat.PROJECTS / "graph-test"
(pdir / "graph").mkdir(parents=True)
(pdir / "project.json").write_text('{"name": "G", "docs": []}')
with mock.patch("chat.subprocess.run", fake_run):
    chat.build_graph(pdir)
args, env = runs[0]
assert args[args.index("--backend") + 1] == "openai" and args[args.index("--model") + 1] == "my-deployment"
assert env["OPENAI_BASE_URL"] == "https://res.openai.azure.com/openai/v1" and env["OPENAI_API_KEY"] == KEY
save(provider="ollama")
ollama_calls = []
with mock.patch("chat.urllib.request.urlopen", lambda req, timeout: ollama_calls.append(req) or io.BytesIO(b'{"message": {"content": "OK"}}')), \
     mock.patch("chat.subprocess.run", fake_run):
    assert c.post("/api/settings/ai/test").json() == {"reply": "OK", "model": "qwen3:32b"}
    chat.build_graph(pdir)
assert ollama_calls[0].full_url == "http://127.0.0.1:11435/api/chat" and "Authorization" not in dict(ollama_calls[0].header_items())
args, env = [run for run in runs if "extract" in run[0]][-1]
assert args[args.index("--backend") + 1] == "ollama" and args[args.index("--model") + 1] == "qwen3:32b" and KEY not in env.values()
print("AI settings: graph backend and switching back to Ollama passed.")
