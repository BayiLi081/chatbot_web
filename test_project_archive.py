"""Run: python test_project_archive.py. A project exported on one computer imports on another exactly as it was:
same ids, records, files, chats and password. Tests use temporary storage and block every model route."""
import io
import json
import os
import tempfile
import uuid
import zipfile
from pathlib import Path
from unittest import mock

os.environ['DATA_DIR'] = tempfile.mkdtemp()
os.environ['CHAT_DIR'] = tempfile.mkdtemp()
import chat
import django

django.setup()
from django.core.files.uploadedfile import SimpleUploadedFile
from django.test import Client
from urllib.parse import urlencode

c = Client(HTTP_HOST='127.0.0.1')
chat.ENV_FILE = Path(tempfile.mkdtemp()) / '.env'
chat.NOTE_PASSWORDS.clear()  # none from the developer's own .env


def send(url, body, method='post', **headers):
    return getattr(c, method)(url, json.dumps(body), content_type='application/json', **headers)


def computer():
    """Point the app at a fresh, empty data folder, as on another computer."""
    root = Path(tempfile.mkdtemp())
    chat.USER_DATA, chat.CHATS, chat.PROJECTS = root, root / 'chats', root / 'projects'
    chat.CHATS.mkdir(); chat.PROJECTS.mkdir()
    chat.NOTE_PASSWORDS.clear(); chat.NOTE_KEYS.clear()
    chat.ENV_FILE = root / '.env'


def make_project(name, other=False):
    """A project in every store: a PDF project with a paper and graph files, a chat, a to-do, a page, a file, an event."""
    pid = c.post('/api/projects', json.dumps({'name': name}), content_type='application/json').json()['id']
    pdir, doc = chat.PROJECTS / pid, str(uuid.uuid4())
    meta = json.loads((pdir / 'project.json').read_text())
    meta['docs'] = [{'id': doc, 'name': 'Paper.pdf', 'pages': 3, 'chunks': 1, 'embedded': True, 'overview': '## Summary\nRadius study'}]
    (pdir / 'project.json').write_text(json.dumps(meta))
    (pdir / f'{doc}.pdf').write_bytes(b'%PDF-1.4 ' + name.encode())
    (pdir / f'{doc}.json').write_text(json.dumps([{'page': 1, 'text': 'passage of ' + name}]))
    (pdir / f'{doc}.npy').write_bytes(b'\x93NUMPY-vectors')
    (pdir / 'graph' / 'graphify-out').mkdir(parents=True)
    (pdir / 'graph' / 'graphify-out' / 'graph.json').write_text('{"nodes": []}')
    cid = str(uuid.uuid4())
    (chat.CHATS / f'{cid}.json').write_text(json.dumps({'title': 'Chat of ' + name, 'category': 'research', 'project': pid,
        'messages': [{'role': 'user', 'content': 'Q', 'files': [{'name': 'a.txt', 'text': 'ATTACHED'}], 'images': ['IMG']}]}))
    os.utime(chat.CHATS / f'{cid}.json', (1_700_000_000, 1_700_000_000))
    assert send('/api/todos', {'title': 'Task of ' + name, 'project': name, 'tags': ['t'], 'completed': True}).status_code == 201
    page = send('/api/notes', {'title': 'Page of ' + name, 'project': name, 'section': 'Methods', 'body': 'BODY'}).json()
    entry = c.post('/api/notes/files?' + urlencode({'project': name}), {'file': SimpleUploadedFile('rec.mp3', b'ID3-' + name.encode())}).json()
    send(f'/api/notes/{page["id"]}', {'body': f'[rec.mp3](/api/notes/files/{entry["id"]}?project={name})'}, 'patch')
    assert send('/api/calendar', {'title': 'Event of ' + name, 'start': '2026-11-20T09:00', 'end': '2026-11-20T10:00',
                                  'color': 'blue', 'project': name}).status_code == 201
    return pid, cid


def snapshot(name, pid, cid, key=''):
    """What the user sees of the project, through the API."""
    h = {'HTTP_X_NOTES_KEYS': key}
    files = [f for f in c.get('/api/notes/files', **h).json() if f['project'] == name]
    data = []
    for f in files:
        r = c.get(f'/api/notes/files/{f["id"]}?' + urlencode({'project': name}), **h)
        data.append(b''.join(r.streaming_content)); r.close()
    pdir = chat.PROJECTS / pid
    return {'todos': [t for t in c.get('/api/todos').json() if t['project'] == name],
            'notes': [n for n in c.get('/api/notes', **h).json() if n['project'] == name],
            'files': files, 'bytes': data,
            'events': [e for e in c.get('/api/calendar').json() if e['project'] == name],
            'project': c.get(f'/api/projects/{pid}').json(),
            'disk': {p.relative_to(pdir).as_posix(): p.read_bytes() for p in sorted(pdir.rglob('*')) if p.is_file()},
            'chat': json.loads((chat.CHATS / f'{cid}.json').read_text()), 'chatTime': (chat.CHATS / f'{cid}.json').stat().st_mtime,
            'names': [n for n in c.get('/api/project-names').json() if n['name'] == name]}


def import_zip(data, password=None, name='Thesis.zip'):
    form = {'file': SimpleUploadedFile(name, data)}
    if password is not None:
        form['password'] = password
    return c.post('/api/project-import', form)


with chat.archive_zip(io.BytesIO(), 'w', 'warm-up') as z:  # pycryptodome probes the platform with a subprocess, once
    z.writestr('a', 'b')
with mock.patch('chat.ask', side_effect=AssertionError('Archive called AI')), \
     mock.patch('chat.embed', side_effect=AssertionError('Archive embedded data')), \
     mock.patch('chat.urllib.request.urlopen', side_effect=AssertionError('Archive used model HTTP')), \
     mock.patch('chat.subprocess.run', side_effect=AssertionError('Archive ran graph extraction')):
    # an ordinary project: plain ZIP, imported on another computer exactly as it was
    computer()
    pid, cid = make_project('Thesis')
    make_project('Elsewhere')  # must stay out of Thesis's archive
    before = snapshot('Thesis', pid, cid)
    r = send('/api/project-export', {'name': 'Thesis'})
    assert r.status_code == 200 and r['Content-Type'] == 'application/zip', r.content
    assert 'Thesis - PAI project.zip' in r['Content-Disposition']
    data = b''.join(r.streaming_content)
    names = zipfile.ZipFile(io.BytesIO(data)).namelist()
    assert not any(i.flag_bits & 1 for i in zipfile.ZipFile(io.BytesIO(data)).infolist())
    assert {'manifest.json', 'todos.json', 'notes.json', 'notes_files.json', 'calendar.json', f'chats/{cid}.json',
            f'projects/{pid}/project.json', f'projects/{pid}/graph/graphify-out/graph.json'} <= set(names)
    assert b'Elsewhere' not in b''.join(zipfile.ZipFile(io.BytesIO(data)).read(n) for n in names)
    assert send('/api/project-export', {'name': 'Nothing here'}).status_code == 404
    assert send('/api/project-export', {'name': ' Thesis'}).status_code == 400

    computer()
    r = import_zip(data)
    assert r.status_code == 201 and r.json() == {'name': 'Thesis', 'id': pid}, r.content
    after = snapshot('Thesis', pid, cid)
    assert after == before, {k: (before[k], after[k]) for k in before if before[k] != after[k]}
    assert import_zip(data).status_code == 409  # the name is taken now
    print('Project archive: plain export and import reproduce papers, graph, chats, to-dos, notes, files and events.')

    # a password-protected project: AES-encrypted ZIP, the same password locks it on the other computer
    computer()
    pid, cid = make_project('Secret')
    key = send('/api/notes/locks', {'project': 'Secret', 'password': 'pw'}).json()['key']
    before = snapshot('Secret', pid, cid, key)
    r = send('/api/project-export', {'name': 'Secret'})
    assert r.status_code == 401 and r.json()['needsPassword']
    assert send('/api/project-export', {'name': 'Secret', 'password': 'nope'}).status_code == 403
    r = send('/api/project-export', {'name': 'Secret', 'password': 'pw'})
    assert r.status_code == 200
    data = b''.join(r.streaming_content)
    plain = zipfile.ZipFile(io.BytesIO(data))
    assert all(i.flag_bits & 1 for i in plain.infolist()), 'every member must be encrypted'
    try:
        plain.read('manifest.json'); raise AssertionError('readable without the password')
    except RuntimeError:
        pass
    assert b'Secret' not in data and b'BODY' not in data and b'ATTACHED' not in data

    computer()
    r = import_zip(data)
    assert r.status_code == 401 and r.json()['needsPassword']
    assert import_zip(data, 'nope').status_code == 403
    assert not any(chat.PROJECTS.iterdir()) and not (chat.USER_DATA / 'notes.json').exists()
    assert import_zip(data, 'pw').status_code == 201
    assert c.get('/api/notes/locks').json() == {'Secret': 1}  # locked again
    assert c.get('/api/notes').json() == [] and c.get('/api/notes/files?project=Secret').status_code == 423
    assert send('/api/notes/unlock', {'project': 'Wrong', 'password': 'pw'}).status_code == 403
    key = send('/api/notes/unlock', {'project': 'Secret', 'password': 'pw'}).json()['key']
    assert snapshot('Secret', pid, cid, key) == before
    assert 'Secret' in chat.ENV_FILE.read_text(encoding='utf-8')
    print('Project archive: protected projects export AES-encrypted and import locked with the same password.')

    # untrusted archives: checked before anything is written
    computer()
    pid, cid = make_project('Thesis')
    good = b''.join(send('/api/project-export', {'name': 'Thesis'}).streaming_content)

    def tampered(change=None, extra=None):
        src, out = zipfile.ZipFile(io.BytesIO(good)), io.BytesIO()
        with zipfile.ZipFile(out, 'w') as z:
            for n in src.namelist():
                z.writestr(n, change(n, src.read(n)) if change else src.read(n))
            for n, b in (extra or {}).items():
                z.writestr(n, b)
        return out.getvalue()

    computer()
    for bad in (tampered(extra={f'projects/{pid}/../../escape.txt': b'x'}), tampered(extra={'surprise.txt': b'x'}),
                tampered(extra={f'projects/{pid}/a:b': b'x'}),
                tampered(lambda n, b: json.dumps([{**json.loads(b)[0], 'project': 'Other'}]).encode() if n == 'todos.json' else b),
                tampered(lambda n, b: b'[{"id": "x"}]' if n == 'notes.json' else b),
                tampered(lambda n, b: json.dumps({**json.loads(b), 'kind': 'hub'}).encode() if n.endswith('project.json') else b),
                tampered(lambda n, b: b'{"title": 1}' if n.startswith('chats/') else b),
                tampered(lambda n, b: json.dumps({**json.loads(b), 'format': 'other'}).encode() if n == 'manifest.json' else b),
                b'not a zip'):
        r = import_zip(bad)
        assert r.status_code == 400, (r.status_code, r.content)
        assert not any(chat.PROJECTS.iterdir()) and not any(chat.CHATS.iterdir()) and not (chat.USER_DATA / 'todos.json').exists()
    assert not (chat.USER_DATA.parent / 'escape.txt').exists()
    with mock.patch('chat.ARCHIVE_MAX_UNPACKED', 10):
        assert import_zip(good).status_code == 413
    send('/api/todos', {'title': 'Mine', 'project': 'Thesis'})
    assert import_zip(good).status_code == 409 and not any(chat.PROJECTS.iterdir())  # a project of that name exists here
    print('Project archive: traversal, unknown files, foreign records, bad shapes and ZIP bombs are refused untouched.')

csrf_client = Client(HTTP_HOST='127.0.0.1', enforce_csrf_checks=True)
assert csrf_client.post('/api/project-export', '{"name": "Thesis"}', content_type='application/json').status_code == 403
assert csrf_client.post('/api/project-import', {'file': SimpleUploadedFile('x.zip', good)}).status_code == 403
print('Project archive: CSRF checks passed.')
