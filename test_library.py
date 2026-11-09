"""Run: python test_library.py. Isolated storage; all AI and graph calls blocked."""
import json
import os
import tempfile
import uuid
from pathlib import Path
from unittest import mock

with tempfile.TemporaryDirectory() as root:
    for env, folder in [('DATA_DIR', ''), ('CHAT_DIR', 'chats'), ('PROJECT_DIR', 'projects'),
                        ('WRITING_DIR', 'writing'), ('SKILLS_DIR', 'skills')]:
        os.environ[env] = str(Path(root) / folder)
    import chat
    import django
    django.setup()
    from django.test import Client

    client = Client(HTTP_HOST='127.0.0.1')
    def send(url, body, method='patch'):
        return getattr(client, method)(url, body, content_type='application/json')
    def snapshot():
        return client.get('/api/library?organize=1').json()
    def collection(name, parent=None):
        r = send('/api/library/collections', {'name': name, 'parent': parent}, 'post')
        assert r.status_code == 201, r.content
        return next(c['id'] for c in r.json()['collections'] if c['name'] == name and c['parent'] == parent)
    def update(ids, changes, status=200):
        r = send('/api/library/items', {'ids': ids, 'changes': changes})
        assert r.status_code == status, r.content
        return r

    cid, pid, did = [str(uuid.uuid4()) for _ in range(3)]
    cfile = chat.CHATS / f'{cid}.json'
    duplicate = {'name': 'duplicate.txt', 'text': 'same'}
    messages = [{'role': 'user', 'content': 'hello', 'files': [duplicate, {'name': '中文.txt', 'text': '中文'}, duplicate], 'images': ['aW1n']}]
    chat.save(cfile, {'title': 'Source chat', 'messages': messages})
    pdir = chat.PROJECTS / pid
    pdir.mkdir()
    chat.save(pdir / 'project.json', {'name': 'Research', 'docs': [{'id': did, 'name': 'Paper.pdf', 'pages': 3}]})
    (pdir / f'{did}.pdf').write_bytes(b'PDF fixture')
    original_chat, original_project = cfile.read_bytes(), (pdir / 'project.json').read_bytes()
    # A read guard proves organization never opens unrelated stores, even when they exist.
    for name in ('daystreaks', 'notes', 'todos', 'calendar'):
        (chat.USER_DATA / f'{name}.json').write_text('PRIVATE-STORE-MARKER')
    read_text = Path.read_text
    def guarded_read(path, *args, **kwargs):
        assert path.name not in {'daystreaks.json', 'notes.json', 'todos.json', 'calendar.json'}
        return read_text(path, *args, **kwargs)

    with mock.patch('chat.ask', side_effect=AssertionError('Library called AI')), \
         mock.patch('chat.embed', side_effect=AssertionError('Library called embeddings')), \
         mock.patch('chat.urllib.request.urlopen', side_effect=AssertionError('Library used network')), \
         mock.patch('chat.subprocess.run', side_effect=AssertionError('Library called graph extraction')), \
         mock.patch.object(Path, 'read_text', guarded_read):
        initial = snapshot()
        assert len(initial['items']) == 5 and initial['collections'] == []
        assert not (chat.USER_DATA / 'library.json').exists(), 'Reading Library must not write data'
        assert isinstance(client.get('/api/library').json(), list)
        files = [i for i in initial['items'] if i['kind'] == 'files']
        first, distinct, last = [i['id'] for i in files]
        paper = next(i['id'] for i in initial['items'] if i['kind'] == 'papers')
        assert first != last and files[1]['size'] == 6
        a, b = collection('Research'), collection('Teaching')
        child = collection('Methods', a)
        update([first, distinct, paper], {'addCollections': [a, child], 'addTags': ['review', 'review'], 'starred': True})
        update([last], {'addCollections': [b], 'tags': ['duplicate-two'], 'label': 'Second copy'})
        update([distinct], {'notes': 'LOCAL-LIBRARY-NOTE', 'author': 'Author', 'year': '2026', 'doi': '10.123/example'})
        # Removing membership preserves the source and all other memberships.
        update([distinct], {'removeCollections': [a], 'addTags': ['spatial']})
        current = next(i for i in snapshot()['items'] if i['id'] == distinct)
        assert current['metadata']['collections'] == [child]
        assert current['metadata']['tags'] == ['review', 'spatial']
        assert cfile.read_bytes() == original_chat and (pdir / 'project.json').read_bytes() == original_project
        assert send('/api/library/collections', {'id': a, 'parent': child}).status_code == 400
        assert send('/api/library/collections', {'id': a, 'parent': a}).status_code == 400
        assert send('/api/library/collections', {'name': 'research'}, 'post').status_code == 400
        assert send('/api/library/collections', {'name': 'x', 'parent': []}, 'post').status_code == 400
        assert send('/api/library/collections', {'id': child, 'parent': b, 'name': 'Moved'}).status_code == 200
        assert send('/api/library/collections', {'id': child, 'parent': a}).status_code == 200
        stored = (chat.USER_DATA / 'library.json').read_bytes()
        for changes in ({'starred': 1}, {'notes': None}, {'tags': 'x'}, {'addCollections': ['missing']},
                        {'label': 'x' * 501}, {'tags': ['']}, {'bogus': True}, {}):
            update([first], changes, 400)
            assert (chat.USER_DATA / 'library.json').read_bytes() == stored
        update([first, 'missing'], {'starred': False}, 404)
        update([], {'starred': False}, 400)
        assert (chat.USER_DATA / 'library.json').read_bytes() == stored
        assert send('/api/library/items', '{').status_code == 400
        assert client.post('/api/library').status_code == 405
        # Source metadata never enters the model payload or handoff context.
        payload = chat.chat_request(messages, {}, [])
        assert 'LOCAL-LIBRARY-NOTE' not in payload.data.decode()
        assert 'PRIVATE-STORE-MARKER' not in json.dumps(snapshot())
        # Locked source chat deletion returns 409 without affecting organization.
        lock = chat.SEND_LOCKS.setdefault(uuid.UUID(cid), chat.threading.Lock())
        delete_url = f'/api/chats/{cid}/0/files/0'
        with lock:
            assert client.delete(delete_url).status_code == 409
        assert client.delete(delete_url).status_code == 200
        remaining = snapshot()['items']
        second = next(i for i in remaining if i['name'] == 'duplicate.txt')
        assert second['metadata']['label'] == 'Second copy'
        assert second['metadata']['collections'] == [b]
        distinct_after = next(i for i in remaining if i['id'] == distinct)
        assert distinct_after['idx'] == 0 and distinct_after['metadata']['notes'] == 'LOCAL-LIBRARY-NOTE'
        assert client.get(f'/api/chats/{cid}/0/files/0').content.decode() == '中文'
        # Deleting a whole branch keeps every source and the other collection's membership.
        assert send('/api/library/collections', {'id': a}, 'delete').status_code == 200
        final = snapshot()
        assert [c['id'] for c in final['collections']] == [b]
        assert len(final['items']) == 4
        assert next(i for i in final['items'] if i['id'] == distinct)['metadata']['collections'] == []
        assert (pdir / f'{did}.pdf').exists()
        # Re-reading the file simulates a restart: no process-only organization state.
        assert chat.library_store()['collections'] == final['collections']
        cfile.unlink()
        assert len(snapshot()['items']) == 1, 'Deleted source chats must not leave visible ghost items'

        # A standalone PDF can be uploaded straight into a nested collection, with no project or AI work.
        from django.core.files.uploadedfile import SimpleUploadedFile
        target = collection('Direct uploads', b)
        doc = chat.pymupdf.open()
        doc.new_page().insert_text((72, 72), 'LIBRARY-PDF-BYTES-LOCAL-ONLY')
        pdf = doc.tobytes()
        doc.close()
        def upload_pdf(content=pdf, name='paper.pdf', destination=target):
            return client.post('/api/library/pdfs?metadata=0&collection=' + destination,
                               {'file': SimpleUploadedFile(name, content, content_type='application/pdf')})
        r = upload_pdf()
        assert r.status_code == 201, r.content
        iid = r.json()['uploaded']
        item = next(i for i in r.json()['items'] if i['id'] == iid)
        assert item['kind'] == 'pdfs' and item['pages'] == 1
        assert item['metadata']['collections'] == [target]
        url = '/api/library/pdfs/' + item['file']
        disk = chat.USER_DATA / 'library_files' / item['file']
        assert disk.read_bytes() == pdf
        r = client.get(url)
        assert r['Content-Type'] == 'application/pdf' and r['X-Content-Type-Options'] == 'nosniff'
        assert 'no-store' in r['Cache-Control']
        assert b''.join(r.streaming_content) == pdf
        r.close()
        assert client.get('/api/library').status_code == 200
        assert len(list(chat.PROJECTS.glob('*/project.json'))) == 1, 'Library upload created a project'
        assert (pdir / 'project.json').read_bytes() == original_project
        update([iid], {'author': 'Local author', 'notes': 'LOCAL-PDF-METADATA', 'addCollections': [b]})
        assert next(i for i in snapshot()['items'] if i['id'] == iid)['metadata']['author'] == 'Local author'
        assert 'LOCAL-PDF-METADATA' not in chat.chat_request(messages, {}, []).data.decode()
        assert 'LIBRARY-PDF-BYTES-LOCAL-ONLY' not in chat.chat_request(messages, {}, []).data.decode()
        before = len(snapshot()['items'])
        for content, name, dest in [(b'bad PDF', 'bad.pdf', target), (b'', 'empty.pdf', target),
                                    (pdf, 'paper.txt', target), (pdf, 'paper.pdf', 'missing')]:
            assert upload_pdf(content, name, dest).status_code == 400
        assert client.post('/api/library/pdfs', {}).status_code == 400
        assert client.get('/api/library/pdfs').status_code == 405
        with mock.patch('chat.MAX_FILE_BYTES', 3):
            assert upload_pdf().status_code == 413
        with mock.patch('chat.MAX_REQUEST_BYTES', 3):
            assert upload_pdf().status_code == 413
        assert len(snapshot()['items']) == before
        # Same filename produces a distinct item; deleting a collection preserves its PDF in My Library.
        duplicate_pdf = upload_pdf().json()['uploaded']
        assert duplicate_pdf != iid
        assert send('/api/library/collections', {'id': target}, 'delete').status_code == 200
        assert disk.exists()
        assert next(i for i in snapshot()['items'] if i['id'] == duplicate_pdf)['metadata']['collections'] == []
        assert next(i for i in snapshot()['items'] if i['id'] == iid)['metadata']['collections'] == [b]
        assert client.delete(url).status_code == 200 and not disk.exists()
        assert iid not in chat.library_store()['items']
        assert client.get(url).status_code == 404 and client.delete(url).status_code == 404
        duplicate_item = next(i for i in snapshot()['items'] if i['id'] == duplicate_pdf)
        assert client.delete('/api/library/pdfs/' + duplicate_item['file']).status_code == 200
        assert len(snapshot()['items']) == 1

    csrf = Client(HTTP_HOST='127.0.0.1', enforce_csrf_checks=True)
    assert csrf.post('/api/library/pdfs', {}).status_code == 403
    assert csrf.delete('/api/library/pdfs/' + str(uuid.uuid4())).status_code == 403
    for method, endpoint in [('post', 'collections'), ('patch', 'collections'), ('delete', 'collections'), ('patch', 'items')]:
        assert getattr(csrf, method)(f'/api/library/{endpoint}', {}, content_type='application/json').status_code == 403
print('Library collections, hierarchy, bulk metadata, persistence, deletion identities, direct PDF upload, validation, CSRF and AI isolation passed.')
