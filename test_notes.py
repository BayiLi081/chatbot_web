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


# Project files remain separate from PDF-project ingestion and AI, and share project access controls.
from django.core.files.uploadedfile import SimpleUploadedFile
from urllib.parse import urlencode

def upload_file(project, name='report.pdf', data=b'LOCAL-FILE-CONTENT', key=''):
    return c.post('/api/notes/files?' + urlencode({'project': project}),
                  {'file': SimpleUploadedFile(name, data)}, HTTP_X_NOTES_KEYS=key)

with mock.patch('chat.ask', side_effect=AssertionError('File operation called AI')), \
     mock.patch('chat.embed', side_effect=AssertionError('File operation embedded data')), \
     mock.patch('chat.urllib.request.urlopen', side_effect=AssertionError('File operation used model HTTP')), \
     mock.patch('chat.subprocess.run', side_effect=AssertionError('File operation called graph extraction')):
    project = 'File lab (A) #2 / 中文'
    r = upload_file(project, data=b'<script>active content must download</script>')
    assert r.status_code == 201, r.content
    entry = r.json()
    url = '/api/notes/files/' + entry['id'] + '?' + urlencode({'project': project})
    disk = chat.USER_DATA / 'notes_files' / entry['id']
    assert disk.is_file() and entry['name'] == 'report.pdf'
    assert c.get('/api/notes/files?' + urlencode({'project': project})).json() == [entry]
    assert c.get('/api/notes/files?project=Elsewhere').json() == []
    assert c.get('/api/notes/files/' + entry['id'] + '?project=Elsewhere').status_code == 404
    assert c.delete('/api/notes/files/' + entry['id'] + '?project=Elsewhere').status_code == 404
    assert disk.is_file()
    r = c.get(url)
    assert r['Content-Type'] == 'application/octet-stream' and r['X-Content-Type-Options'] == 'nosniff'
    assert r['Content-Disposition'].startswith('attachment;') and 'no-store' in r['Cache-Control']
    assert b''.join(r.streaming_content) == disk.read_bytes()
    r.close()
    for section in ('Methods', 'Results'):
        page = send('/api/notes', {'project': project, 'section': section, 'body': '[Report](' + url + ')'}).json()
        assert c.get('/api/notes/' + page['id']).json()['body'] == '[Report](' + url + ')'
    # File ownership is project-wide and survives deletion of pages.
    c.delete('/api/notes/' + page['id'])
    assert c.get('/api/notes/files?' + urlencode({'project': project})).json() == [entry]
    assert upload_file('').status_code == 400
    assert c.post('/api/notes/files?project=X', {}).status_code == 400
    with mock.patch('chat.MAX_FILE_BYTES', 3):
        assert upload_file(project, data=b'1234').status_code == 413
    with mock.patch('chat.MAX_REQUEST_BYTES', 3):
        assert upload_file(project).status_code == 413
    assert len(c.get('/api/notes/files').json()) == 1
    # Identical names are distinct uploads; filenames never control storage paths.
    duplicate = upload_file(project).json()
    assert duplicate['id'] != entry['id']
    assert c.delete('/api/notes/files/' + duplicate['id'] + '?' + urlencode({'project': project})).status_code == 200
    key = send('/api/notes/locks', {'project': project, 'password': 'pw'}).json()['key']
    assert c.get('/api/notes/files').json() == []
    assert c.get(url).status_code == 423 and c.delete(url).status_code == 423
    assert upload_file(project).status_code == 423
    assert c.get('/api/notes/files?' + urlencode({'project': project})).status_code == 423
    assert c.get('/api/notes/files', HTTP_X_NOTES_KEYS=key).json() == [entry]
    r = c.get(url, HTTP_X_NOTES_KEYS=key)
    assert r.status_code == 200
    r.close()
    added = upload_file(project, key=key).json()
    assert c.delete('/api/notes/files/' + added['id'] + '?' + urlencode({'project': project}), HTTP_X_NOTES_KEYS=key).status_code == 200
    c.delete('/api/notes/unlock', HTTP_X_NOTES_KEYS=key)
    assert c.get(url, HTTP_X_NOTES_KEYS=key).status_code == 423
    key = send('/api/notes/unlock', {'project': project, 'password': 'pw'}).json()['key']
    chat.NOTE_KEYS[key] = (project, chat.time.time() - 1)
    assert c.get(url, HTTP_X_NOTES_KEYS=key).status_code == 423
    key = send('/api/notes/unlock', {'project': project, 'password': 'pw'}).json()['key']
    assert c.delete(url, HTTP_X_NOTES_KEYS=key).status_code == 200
    assert not disk.exists() and c.get(url, HTTP_X_NOTES_KEYS=key).status_code == 404
assert csrf_client.post('/api/notes/files?project=X', {'file': SimpleUploadedFile('x.txt', b'x')}).status_code == 403
assert csrf_client.delete(url).status_code == 403
print('Notes project file upload, shared citations, download, deletion, limits, CSRF, locks and AI isolation passed.')

# Moving a file (e.g. a voice recording out of Unorganised) needs the destination unlocked and never calls AI.
with mock.patch('chat.ask', side_effect=AssertionError('File move called AI')), \
     mock.patch('chat.embed', side_effect=AssertionError('File move embedded data')):
    rec = upload_file('Unorganised', '20261115-093000-Unorganised-01.mp3', b'ID3-AUDIO').json()
    old = '/api/notes/files/' + rec['id'] + '?project=Unorganised'
    key = send('/api/notes/locks', {'project': 'Move target', 'password': 'pw'}).json()['key']
    assert send(old, {'project': 'Move target'}, 'patch').status_code == 423
    assert send(old, {'project': ' padded '}, 'patch').status_code == 400
    assert send(old, ['Move target'], 'patch').status_code == 400
    r = c.patch(old, {'project': 'Move target'}, content_type='application/json', HTTP_X_NOTES_KEYS=key)
    assert r.status_code == 200 and r.json() == rec | {'project': 'Move target'}
    assert c.get(old).status_code == 404 and c.get('/api/notes/files?project=Unorganised').json() == []
    r = c.get('/api/notes/files/' + rec['id'] + '?project=Move%20target', HTTP_X_NOTES_KEYS=key)
    assert b''.join(r.streaming_content) == b'ID3-AUDIO'
    r.close()
assert csrf_client.patch(old, {'project': 'X'}, content_type='application/json').status_code == 403
print('Notes project file move: locks, validation, CSRF and AI isolation passed.')

# A written citation may reach Ask as note text; neither file bytes nor unrelated file metadata may follow it.
file_only_marker = b'NOTES-UPLOADED-BYTES-NEVER-IN-MODEL'
entry = upload_file('Citation AI boundary', 'cited-private.txt', file_only_marker).json()
citation = '[Cited report](/api/notes/files/' + entry['id'] + '?project=Citation%20AI%20boundary)'
sent.clear()
with mock.patch('chat.urllib.request.urlopen', model), \
     mock.patch('chat.embed', side_effect=AssertionError('Ask embedded a Notes upload')), \
     mock.patch('chat.subprocess.run', side_effect=AssertionError('Ask graphed a Notes upload')):
    r = send(f'/api/chats/{uuid.uuid4()}/send', {'text': 'Discuss my note',
             'files': [{'name': 'Notes - Citation AI boundary.md', 'text': '# My note\n' + citation}]})
    b''.join(r.streaming_content)
model_input = json.dumps(sent)
assert len(sent) == 1 and citation in model_input
assert file_only_marker.decode() not in model_input and 'cited-private.txt' not in model_input
assert 'DAYSTREAK-MARKER' not in model_input and 'OTHER-PROJECT-NOTE' not in model_input
print('Notes Ask citation boundary passed: only written citation text, never uploaded bytes or metadata.')

# A Notes Ask chat may read cited files: only those the model asks for, only if the notes link them, never while locked.
pdf = chat.pymupdf.open()
pdf.new_page().insert_text((72, 72), 'CHOSEN-PDF-TEXT')
chosen = upload_file('Ask files', 'chosen.pdf', pdf.tobytes()).json()
skipped = upload_file('Ask files', 'skipped.txt', b'SKIPPED-FILE-TEXT').json()
uncited = upload_file('Ask files', 'uncited.txt', b'UNCITED-FILE-TEXT').json()
link = lambda f: '[' + f['name'] + '](/api/notes/files/' + f['id'] + '?project=Ask%20files)'
notes_file = {'name': 'Notes - Ask files.md', 'text': '# Notes\n' + link(chosen) + ' radius study\n' + link(skipped) + ' other'}
reads = []  # the ids the mock model asks to read, one per round
def tool_model(req, timeout):
    payload = json.loads(req.data)
    if payload.get('stream') is False:
        raise urllib.error.URLError('no one-shot model here')
    sent.append(payload)
    if reads:
        call = {'function': {'name': 'read_cited_file', 'arguments': {'id': reads.pop(0)}}}
        return io.BytesIO(json.dumps({'message': {'content': '', 'tool_calls': [call]}}).encode() + b'\n')
    return io.BytesIO(b'{"message": {"content": "Done."}}\n{"done": true}\n')
def ask_chat(cid, ids, key='', **body):
    reads[:] = ids
    sent.clear()
    r = c.post(f'/api/chats/{cid}/send', {'text': 'What radius?', **body}, content_type='application/json', HTTP_X_NOTES_KEYS=key)
    return b''.join(r.streaming_content)
note_tool = lambda payload: next((t['function'] for t in payload.get('tools', []) if t['function']['name'] == 'read_cited_file'), None)
with mock.patch('chat.urllib.request.urlopen', tool_model), \
     mock.patch('chat.embed', side_effect=AssertionError('Ask embedded a Notes upload')), \
     mock.patch('chat.subprocess.run', side_effect=AssertionError('Ask graphed a Notes upload')):
    cid = uuid.uuid4()
    out = ask_chat(cid, [chosen['id']], notesAsk=True, files=[notes_file])
    assert sorted(note_tool(sent[0])['parameters']['properties']['id']['enum']) == sorted([chosen['id'], skipped['id']])
    assert 'CHOSEN-PDF-TEXT' not in json.dumps(sent[0])  # nothing is read until the model asks
    assert 'CHOSEN-PDF-TEXT' in json.dumps(sent[1]) and b'chosen.pdf' in out
    assert 'SKIPPED-FILE-TEXT' not in json.dumps(sent) and 'UNCITED-FILE-TEXT' not in json.dumps(sent)
    ask_chat(cid, [uncited['id']])  # a follow-up keeps the mode; an id the notes don't link is refused
    assert note_tool(sent[0]) and 'UNCITED-FILE-TEXT' not in json.dumps(sent)
    ask_chat(uuid.uuid4(), [], files=[notes_file])  # the same notes in an ordinary chat: no tool
    assert note_tool(sent[0]) is None
    key = send('/api/notes/locks', {'project': 'Ask files', 'password': 'pw'}).json()['key']
    ask_chat(cid, [skipped['id']])
    assert 'SKIPPED-FILE-TEXT' not in json.dumps(sent) and 'is locked' in json.dumps(sent[1])
    ask_chat(cid, [skipped['id']], key=key)
    assert 'SKIPPED-FILE-TEXT' in json.dumps(sent[1])
    assert 'DAYSTREAK-MARKER' not in json.dumps(sent) and 'OTHER-PROJECT-NOTE' not in json.dumps(sent)
# long PDFs are read a page range at a time
pdf = chat.pymupdf.open()
for n in (1, 2, 3):
    pdf.new_page().insert_text((72, 72), f'PAGE-{n}-' + 'x' * 40)
paged = upload_file('Paged', 'long.pdf', pdf.tobytes()).json()
with mock.patch('chat.input_budget', lambda _: 300):  # a third, 100 bytes: one page per read
    first, second, last = (chat.read_note_file(paged, p) for p in ('x', 2, 99))
assert 'PAGE-1-' in first and 'PAGE-2-' not in first and 'read from page 2' in first
assert 'PAGE-2-' in second and 'read from page 3' in second and 'PAGE-3-' in last and 'Stopped' not in last
print('Notes Ask cited files: chosen files only, linked only, Ask chats only, locks, paging and isolation passed.')

# One project list for To-do, Notes and the Projects panel: names and counts only, matched exactly, hubs apart, no AI.
with mock.patch('chat.ask', side_effect=AssertionError('Project names called AI')), \
     mock.patch('chat.embed', side_effect=AssertionError('Project names embedded data')), \
     mock.patch('chat.urllib.request.urlopen', side_effect=AssertionError('Project names used model HTTP')):
    for title, extra in (('Open', {}), ('Done', {'completed': True}), ('Binned', {'trashed': True})):
        assert send('/api/todos', {'title': title, 'project': 'PhD!', **extra}).status_code == 201
    send('/api/todos', {'title': 'Only binned', 'project': 'Gone', 'trashed': True})
    send('/api/notes', {'title': 'Plan', 'body': 'NOTE-BODY-NOT-LISTED', 'project': 'Notes only'})
    send('/api/projects', {'name': 'Papers only'})
    send('/api/projects', {'name': 'Hub only', 'kind': 'hub'})
    r = c.get('/api/project-names')
    listed = {n['name']: n for n in r.json()}
    assert listed['PhD!'] == {'name': 'PhD!', 'todos': 1, 'notes': 0, 'events': 0} and listed['Notes only']['notes'] == 1
    assert 'Papers only' in listed and 'Hub only' not in listed and 'Gone' not in listed and 'phd!' not in listed
    assert {'Ask files', 'Citation AI boundary'} <= set(listed)  # Notes files and password-protected projects count too
    assert 'NOTE-BODY-NOT-LISTED' not in r.content.decode() and 'no-store' in r['Cache-Control']
    # one PDF project per name, so the panel, To-do and Notes mean the same project; hubs stay separate
    assert send('/api/projects', {'name': ' Papers only '}).status_code == 400
    assert send('/api/projects', {'name': 'Papers only', 'kind': 'hub'}).status_code == 200
    long_name = 'P' * 120
    send('/api/todos', {'title': 'Long', 'project': long_name})
    pid = send('/api/projects', {'name': long_name}).json()['id']
    assert c.get(f'/api/projects/{pid}').json()['name'] == long_name
assert csrf_client.post('/api/projects', {'name': 'blocked'}, content_type='application/json').status_code == 403
print('Shared project names: To-do, Notes and PDF projects listed once, hubs apart, counts, unique names and no AI passed.')

# A Notes Ask chat from a password-protected project is protected by that password: found from its attached notes, so
# chats made before this check are covered too. Without the project's key nothing of it is shown, sent or summarised.
key = send('/api/notes/locks', {'project': 'Locked chat', 'password': 'pw'}).json()['key']
exported = ('# Notes: Locked chat › Methods\n\n1 page from my own notebook.\n\n---\n\n## Secret\n'
            '_Locked chat › Methods · last edited 11/11/2026_\n\nLOCKED-CHAT-NOTE\n')
question = {'text': 'SECRET-QUESTION', 'files': [{'name': 'Notes - Locked chat - Methods.md', 'text': exported}]}
post = lambda url, body, key='': c.post(url, body, content_type='application/json', HTTP_X_NOTES_KEYS=key)
cid = uuid.uuid4()
sent.clear()
with mock.patch('chat.urllib.request.urlopen', model):
    assert post(f'/api/chats/{cid}/send', question).status_code == 423 and not sent
    b''.join(post(f'/api/chats/{cid}/send', question, key).streaming_content)
    assert sent and post(f'/api/chats/{cid}/send', {'text': 'more'}).status_code == 423
    listed = c.get('/api/chats')
    entry = next(x for x in listed.json() if x['id'] == str(cid))
    assert entry['title'] == 'Notes chat · Locked chat' and entry['notesLock'] == 'Locked chat'
    assert 'SECRET-QUESTION' not in listed.content.decode()
    assert c.get(f'/api/chats/{cid}').status_code == 423
    r = c.get(f'/api/chats/{cid}', HTTP_X_NOTES_KEYS=key)
    assert r.status_code == 200 and 'LOCKED-CHAT-NOTE' in r.content.decode() and 'no-store' in r['Cache-Control']
    assert c.get(f'/api/chats/{cid}/0/files/0').status_code == 423
    for url in (f'/api/chats/{cid}/compact', f'/api/chats/{cid}/handoff'):
        assert post(url, {}).status_code == 423
    assert c.patch(f'/api/chats/{cid}', {'category': 'work'}, content_type='application/json').status_code == 423
    assert c.patch(f'/api/chats/{cid}', {'category': 'work'}, content_type='application/json', HTTP_X_NOTES_KEYS=key).status_code == 200
    assert 'LOCKED-CHAT-NOTE' not in c.get('/api/library').content.decode()
    other = uuid.uuid4()
    b''.join(c.post(f'/api/chats/{other}/send', {'text': 'Ordinary work chat', 'category': 'work'}, content_type='application/json').streaming_content)
    sent.clear()
    r = post(f'/api/chats/{uuid.uuid4()}/summary', {'category': 'work'}, key)  # even unlocked: a summary has no password
    b''.join(r.streaming_content)
    assert sent and 'Ordinary work chat' in json.dumps(sent)
    assert 'SECRET-QUESTION' not in json.dumps(sent) and 'LOCKED-CHAT-NOTE' not in json.dumps(sent)
assert c.delete(f'/api/chats/{cid}').status_code == 423
assert c.delete(f'/api/chats/{cid}', HTTP_X_NOTES_KEYS=key).status_code == 200
print('Protected Notes Ask chats: hidden title, password to open, send, compact, hand off, edit and delete, no Library or summary passed.')
