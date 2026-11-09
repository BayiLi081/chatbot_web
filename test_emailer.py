"""Emailer chats: prompt and name on every reply, saved mode, deletion of unsaved chats and data isolation."""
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
(chat.USER_DATA / 'daystreaks.json').write_text('DAYSTREAK-SECRET')
sent, during_reply = [], []
def model(req, timeout):
    payload = json.loads(req.data)
    if payload.get('stream') is False:
        return io.BytesIO(b'{"message":{"content":"Email chat"}}')
    sent.append(payload)
    while during_reply:
        during_reply.pop()()
    return io.BytesIO(b'{"message":{"content":"Here is what it means."}}\n{"done":true}\n')
def send(cid, **body):
    r = client.post(f'/api/chats/{cid}/send', {'text':'Dear Alex, please send the form by Friday.', **body}, content_type='application/json')
    if r.status_code == 200:
        b''.join(r.streaming_content)
    return r
system = lambda: sent[-1]['messages'][0]['content']
stored = lambda cid: json.loads((chat.CHATS / f'{cid}.json').read_text())
patch = lambda cid, body: client.patch(f'/api/chats/{cid}', body, content_type='application/json')
with mock.patch('chat.urllib.request.urlopen', model):
    cid = uuid.uuid4()
    assert send(cid, emailer=True, emailerName='Alex Tan', files=[{'name':'mail.txt','text':'EMAIL-ATTACHMENT'}]).status_code == 200
    assert 'You are Emailer' in system() and 'Alex Tan' in system() and chat.EMAILER_NO_NAME not in system()
    assert stored(cid)['emailer'] is True and stored(cid)['ephemeral'] is True
    # unsaved: hidden from the sidebar, the Library and category summaries
    assert next(c for c in client.get('/api/chats').json() if c['id'] == str(cid))['ephemeral'] is True
    assert not any(it.get('chat') == str(cid) for it in chat.library_items())
    # follow-ups keep the mode without the flag, and pick up a changed name
    send(cid, emailer=True, emailerName='Sam')
    assert 'Sam' in system()
    send(cid, emailer=False)
    assert 'You are Emailer' in system() and 'Sam' in system()
    send(uuid.uuid4())
    assert 'You are Emailer' not in json.dumps(sent[-1])
    # Saved mode keeps the chat like any other; turning it off makes it unsaved again
    assert patch(cid, {'saved': True}).status_code == 200 and 'ephemeral' not in stored(cid)
    assert any(it.get('chat') == str(cid) for it in chat.library_items())
    assert patch(cid, {'saved': 'yes'}).status_code == 400
    normal = uuid.uuid4()
    send(normal)
    assert patch(normal, {'saved': True}).status_code == 400
    assert patch(cid, {'saved': False}).status_code == 200 and stored(cid)['ephemeral'] is True
    # leaving an unsaved chat deletes it, even while it is still answering
    assert client.delete(f'/api/chats/{cid}').status_code == 200 and not (chat.CHATS / f'{cid}.json').exists()
    busy = uuid.uuid4()
    send(busy, emailer=True)
    assert chat.EMAILER_NO_NAME in system()
    during_reply.append(lambda: client.delete(f'/api/chats/{busy}'))
    send(busy, emailer=True)
    assert not (chat.CHATS / f'{busy}.json').exists() and not chat.DISCARD
    # created in Saved mode: kept; leftovers of a closed tab are swept, saved chats are not
    kept, left = uuid.uuid4(), uuid.uuid4()
    send(kept, emailer=True, saved=True)
    send(left, emailer=True)
    assert 'ephemeral' not in stored(kept)
    chat.sweep_unsaved()
    assert (chat.CHATS / f'{kept}.json').exists() and (chat.CHATS / f'{normal}.json').exists()
    assert not (chat.CHATS / f'{left}.json').exists()
    assert send(uuid.uuid4(), emailer='true').status_code == 400
    assert send(uuid.uuid4(), emailer=True, emailerName=5).status_code == 400
assert 'DAYSTREAK-SECRET' not in json.dumps(sent)
print('Emailer prompt, name, saved mode, unsaved deletion (idle, mid-reply, sweep) and isolation passed.')
