"""Run: python test_notes.py. Tests use temporary storage and block model access."""
import io
import json
import os
import tempfile
import urllib.error
import uuid
from unittest import mock

os.environ['DATA_DIR'] = tempfile.mkdtemp()
os.environ['CHAT_DIR'] = tempfile.mkdtemp()
import chat
import django

django.setup()
from django.test import Client

c = Client(HTTP_HOST='127.0.0.1')

def send(url, body, method='post'):
    return getattr(c, method)(url, body, content_type='application/json')

marker = 'PRIVATE-NOTE-SHOULD-NEVER-REACH-AI'
with mock.patch('chat.ask', side_effect=AssertionError('Notes called AI')), \
     mock.patch('chat.embed', side_effect=AssertionError('Notes called embeddings')), \
     mock.patch('chat.urllib.request.urlopen', side_effect=AssertionError('Notes used model HTTP')), \
     mock.patch('chat.subprocess.run', side_effect=AssertionError('Notes called graph extraction')):
    assert c.get('/api/notes').json() == []
    # a draft: no project, so it waits under "To be classified" and cannot have a section
    r = send('/api/notes', {'title': '  Idea  ', 'body': marker + '\n\n- **bold**', 'section': 'Ignored'})
    assert r.status_code == 201, r.content
    draft = r.json()
    url = '/api/notes/' + draft['id']
    assert (draft['title'], draft['project'], draft['section']) == ('Idea', '', '')
    assert draft['body'].startswith(marker) and draft['createdAt'] == draft['updatedAt']
    assert c.get(url).json() == draft
    assert json.loads((chat.USER_DATA / 'notes.json').read_text())[0]['body'].startswith(marker)
    assert not any((chat.USER_DATA / f).exists() for f in ('todos.json', 'calendar.json', 'daystreaks.json'))
    # filing it: a partial update keeps the other fields
    r = send(url, {'project': ' Thesis ', 'section': ' Methods '}, 'patch')
    assert r.status_code == 200, r.content
    filed = r.json()
    assert (filed['project'], filed['section'], filed['title']) == ('Thesis', 'Methods', 'Idea')
    assert filed['createdAt'] == draft['createdAt'] and filed['updatedAt'] >= draft['updatedAt']
    assert send(url, {'project': ''}, 'patch').json()['section'] == ''  # back to drafts drops the section
    assert send('/api/notes', {}).json()['title'] == ''  # an untitled page, as a new section or project starts with
    for bad in [[], 'text', {'title': 5}, {'body': None}, {'project': ['a']}, {'title': 'x' * 201},
                {'project': 'p' * 121}, {'body': 'b' * 200_001}]:
        assert send(url, bad, 'patch').status_code == 400, bad
    assert send('/api/notes', '{').status_code == 400
    assert c.patch('/api/notes').status_code == 405
    assert send(url, {}).status_code == 405
    assert c.get('/api/notes/00000000-0000-0000-0000-000000000000').status_code == 404
    assert c.delete(url).status_code == 200 and c.get(url).status_code == 404
    assert len(c.get('/api/notes').json()) == 1
    assert c.get('/icons/notebook.svg').status_code == 200
csrf_client = Client(HTTP_HOST='127.0.0.1', enforce_csrf_checks=True)
assert csrf_client.post('/api/notes', {'title': 'blocked'}, content_type='application/json').status_code == 403
print('Notes CRUD, drafts, moving, validation, AI isolation and CSRF checks passed.')

# Ask project / section / page: the browser attaches the chosen scope's notes to a new chat (see test_notes.js for the
# scoping). The server must send exactly that attachment: never other notes from notes.json, nor any other store.
send('/api/notes', {'title': 'Other', 'body': 'OTHER-PROJECT-NOTE', 'project': 'Elsewhere'})
send('/api/daystreaks', {'title': 'DAYSTREAK-MARKER', 'since': '2020-01-01', 'today': '2026-10-25'})
sent = []
def model(req, timeout):
    payload = json.loads(req.data)
    if payload.get('stream') is False:  # the chat title: not needed here
        raise urllib.error.URLError('no one-shot model here')
    sent.append(payload)
    return io.BytesIO(b'{"message": {"content": "You chose 200 m."}}\n{"done": true}\n')
attached = '# Notes: Thesis\n\n1 page from my own notebook.\n\n---\n\n## Idea\nASKED-NOTE: use a 200 m radius'
with mock.patch('chat.urllib.request.urlopen', model):
    r = send(f'/api/chats/{uuid.uuid4()}/send', {'text': 'What radius did I pick?', 'files': [{'name': 'Notes - Thesis.md', 'text': attached}]})
    b''.join(r.streaming_content)
model_input = json.dumps(sent)
assert len(sent) == 1 and 'ASKED-NOTE' in model_input and 'Notes - Thesis.md' in model_input
assert 'OTHER-PROJECT-NOTE' not in model_input and 'DAYSTREAK-MARKER' not in model_input
print('Notes Ask boundary checks passed: only the attached scope reaches the model.')

# Project passwords: hashed into a .env (a temporary one here), enforced by the server, unlocked by a key in memory
chat.ENV_FILE = chat.Path(tempfile.mkdtemp()) / '.env'
chat.ENV_FILE.write_text('OLLAMA_MODEL=keep-me  # a setting\n')
chat.NOTE_PASSWORDS.clear()
secret = send('/api/notes', {'title': 'Plan', 'body': 'SECRET-NOTE', 'project': 'Lab #2 notes'}).json()
open_page = send('/api/notes', {'title': 'Open', 'body': 'x', 'project': 'Public'}).json()
surl = '/api/notes/' + secret['id']
keyed = lambda key, url, body=None, method='get': getattr(c, method)(url, body, content_type='application/json', HTTP_X_NOTES_KEYS=key)
with mock.patch('chat.time.sleep'):  # the wrong-password delay
    r = send('/api/notes/locks', {'project': 'Lab #2 notes', 'password': 'first pw'})
    assert r.status_code == 200, r.content
    key = r.json()['key']  # whoever sets it stays unlocked
    env = chat.ENV_FILE.read_text()
    assert env.startswith('OLLAMA_MODEL=keep-me  # a setting\n') and 'first pw' not in env
    line = env.splitlines()[1]
    name, _, rest = line.partition('=')
    assert bytes.fromhex(name[len('NOTES_PASSWORD_'):]).decode() == 'Lab #2 notes' and rest.startswith('pbkdf2_sha256$')
    os.environ.pop(name, None); chat.load_env(chat.ENV_FILE)  # reads back whole, despite the '#' in the name
    assert chat.check_password('first pw', os.environ[name]) and not chat.check_password('guess', os.environ[name])
    # locked: left out of the list, and every read, write, move or delete is refused
    assert [n['id'] for n in c.get('/api/notes').json()] == [n['id'] for n in c.get('/api/notes').json() if n['project'] != 'Lab #2 notes']
    assert 'SECRET-NOTE' not in c.get('/api/notes').content.decode()
    assert c.get('/api/notes/locks').json() == {'Lab #2 notes': 1}
    assert c.get(surl).status_code == 423 and send(surl, {'body': 'x'}, 'patch').status_code == 423 and c.delete(surl).status_code == 423
    assert send('/api/notes', {'title': 'Sneak in', 'project': 'Lab #2 notes'}).status_code == 423
    assert send('/api/notes/' + open_page['id'], {'project': 'Lab #2 notes'}, 'patch').status_code == 423
    assert send('/api/notes/locks', {'project': 'Lab #2 notes', 'password': 'take over'}).status_code == 423
    assert c.delete('/api/notes/locks', {'project': 'Lab #2 notes'}, content_type='application/json').status_code == 423
    for bad in [{'project': 'Lab #2 notes', 'password': 'wrong'}, {'project': 'Public', 'password': 'x'}, {'project': ['a']}, {}]:
        assert send('/api/notes/unlock', bad).status_code in (400, 403), bad
    # unlocked with the right password: visible and editable with the key
    key2 = send('/api/notes/unlock', {'project': 'Lab #2 notes', 'password': 'first pw'}).json()['key']
    assert any(n['body'] == 'SECRET-NOTE' for n in keyed(key2, '/api/notes').json())
    assert keyed(f'junk,{key2}', surl, {'body': 'SECRET-EDITED'}, 'patch').status_code == 200
    assert keyed(key2, '/api/notes/locks', {'project': 'Lab #2 notes', 'password': 'second pw'}, 'post').status_code == 200
    assert send('/api/notes/unlock', {'project': 'Lab #2 notes', 'password': 'first pw'}).status_code == 403
    # locking again forgets the keys; expired keys stop working too
    assert keyed(f'{key},{key2}', '/api/notes/unlock', None, 'delete').status_code == 200
    assert keyed(key2, surl).status_code == 423
    key3 = send('/api/notes/unlock', {'project': 'Lab #2 notes', 'password': 'second pw'}).json()['key']
    chat.NOTE_KEYS[key3] = ('Lab #2 notes', chat.time.time() - 1)
    assert keyed(key3, surl).status_code == 423
    # removing the password needs it unlocked, and deletes the .env line
    key4 = send('/api/notes/unlock', {'project': 'Lab #2 notes', 'password': 'second pw'}).json()['key']
    assert keyed(key4, '/api/notes/locks', {'project': 'Lab #2 notes'}, 'delete').status_code == 200
    assert chat.ENV_FILE.read_text() == 'OLLAMA_MODEL=keep-me  # a setting\n' and c.get('/api/notes/locks').json() == {}
    assert c.get(surl).json()['body'] == 'SECRET-EDITED'
assert csrf_client.post('/api/notes/unlock', {'project': 'x', 'password': 'y'}, content_type='application/json').status_code == 403
assert csrf_client.post('/api/notes/locks', {'project': 'x', 'password': 'y'}, content_type='application/json').status_code == 403
print('Notes project passwords: .env hashing, server-side locking, unlock keys, change, relock, expiry and removal checks passed.')
