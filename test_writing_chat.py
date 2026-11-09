"""Writing library entry: profile enforcement, persistence, compaction and data isolation."""
import io
import json
import os
import tempfile
import uuid
from unittest import mock

root = tempfile.mkdtemp()
for key, sub in [('DATA_DIR',''),('CHAT_DIR','chats'),('PROJECT_DIR','projects'),('WRITING_DIR','writing'),('SKILLS_DIR','skills')]:
    os.environ[key] = root + '/' + sub
import chat
import django
django.setup()
from django.test import Client
client = Client(HTTP_HOST='127.0.0.1')
chat.WRITING.mkdir(parents=True)
chat.save(chat.WRITING / 'library.json', {'samples': [], 'style': 'STYLE-MARKER: short precise sentences.'})
(chat.WRITING / 'private.txt').write_text('RAW-SAMPLE-SECRET')
(chat.USER_DATA / 'daystreaks.json').write_text('DAYSTREAK-SECRET')
sent = []
def model(req, timeout):
    payload = json.loads(req.data)
    if payload.get('stream') is False:
        return io.BytesIO(b'{"message":{"content":"Writing chat"}}')
    sent.append(payload)
    return io.BytesIO(b'{"message":{"content":"A clear answer."}}\n{"done":true}\n')
def send(cid, **body):
    r = client.post(f'/api/chats/{cid}/send', {'text':'Please help', **body}, content_type='application/json')
    if r.status_code == 200:
        b''.join(r.streaming_content)
    return r
with mock.patch('chat.urllib.request.urlopen', model):
    cid = uuid.uuid4()
    assert send(cid, writingStyle=True).status_code == 200
    assert 'STYLE-MARKER' in sent[-1]['messages'][0]['content']
    stored = client.get(f'/api/chats/{cid}').json()
    assert stored['writingStyle'] is True
    # No flag needed on follow-ups or a reopened chat. Explicit false cannot disable saved mode.
    assert send(cid, writingStyle=False).status_code == 200
    assert 'STYLE-MARKER' in sent[-1]['messages'][0]['content']
    stored = client.get(f'/api/chats/{cid}').json()
    stored['messages'].append({'role':'compact','content':'Summary'})
    chat.save(chat.CHATS / f'{cid}.json',stored)
    chat.save(chat.WRITING / 'library.json', {'samples': [], 'style': 'UPDATED-STYLE-MARKER'})
    send(cid)
    assert 'UPDATED-STYLE-MARKER' in sent[-1]['messages'][0]['content']
    normal = uuid.uuid4()
    send(normal)
    assert 'UPDATED-STYLE-MARKER' not in json.dumps(sent[-1])
    chat.save(chat.WRITING / 'library.json', {'samples': [], 'style': None})
    send(cid)
    assert chat.NO_STYLE in sent[-1]['messages'][0]['content']
    assert send(uuid.uuid4(), writingStyle='true').status_code == 400
assert 'RAW-SAMPLE-SECRET' not in json.dumps(sent)
assert 'DAYSTREAK-SECRET' not in json.dumps(sent)
print('Writing chat profile enforcement, follow-ups, saved mode, compaction, updated profiles and isolation passed.')
