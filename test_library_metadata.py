"""Run: python test_library_metadata.py. Fake AI; isolated PDF and Library storage."""
import io
import json
import os
import tempfile
import threading
import time
import uuid
from pathlib import Path
from unittest import mock

root = tempfile.TemporaryDirectory()
for key, folder in [('DATA_DIR',''), ('CHAT_DIR','chats'), ('PROJECT_DIR','projects'), ('WRITING_DIR','writing')]:
    os.environ[key] = str(Path(root.name) / folder)
import chat
import django
django.setup()
from django.test import Client
from django.core.files.uploadedfile import SimpleUploadedFile
c = Client(HTTP_HOST='127.0.0.1')
text = 'Evidence Based Mobility\nAlice Lee; Bob Tan\nJournal of Mobility\nPublished 2026\nDOI: 10.1234/mobility.2026\n'
doc = chat.pymupdf.open()
doc.new_page().insert_text((72, 72), text)
pdf = doc.tobytes()
doc.close()
fields = {'label':'Evidence Based Mobility', 'author':'Alice Lee; Bob Tan', 'year':'2026',
          'publication':'Journal of Mobility', 'doi':'10.1234/mobility.2026'}
reply = {k:{'value':v, 'quote':v, 'page':1} for k,v in fields.items()}
sent = []
def model(req, timeout):
    assert req.full_url.endswith('/api/chat'), 'Unexpected AI/network route'
    payload = json.loads(req.data)
    sent.append(payload)
    return io.BytesIO(json.dumps({'message':{'content':json.dumps(reply)}}).encode())
def upload(data=pdf, auto=True):
    r = c.post('/api/library/pdfs' + ('' if auto else '?metadata=0'),
               {'file': SimpleUploadedFile('source.pdf', data, content_type='application/pdf')})
    assert r.status_code == 201, r.content
    return r.json()
def item(iid):
    return next(i for i in c.get('/api/library?organize=1').json()['items'] if i['id']==iid)
def wait(job):
    until = time.monotonic() + 8
    while time.monotonic() < until:
        current = c.get('/api/jobs/' + job['id']).json()
        if current['status'] != 'running': return current
        time.sleep(.01)
    raise AssertionError('Metadata job did not finish')
def patch(iid, changes):
    r = c.patch('/api/library/items', {'ids':[iid], 'changes':changes}, content_type='application/json')
    assert r.status_code == 200, r.content

# Unrelated stores must never enter extraction; organization fields must never be model inputs.
for name in ('notes', 'todos', 'daystreaks', 'calendar'):
    (chat.USER_DATA / (name + '.json')).write_text('UNRELATED-PRIVATE-MARKER')
with mock.patch('chat.urllib.request.urlopen', model), \
     mock.patch('chat.embed', side_effect=AssertionError('Metadata called embeddings')), \
     mock.patch('chat.subprocess.run', side_effect=AssertionError('Metadata called graph extraction')):
    result = upload()
    assert result['job']['kind']=='library-metadata'
    assert wait(result['job'])['status']=='done'
    extracted = item(result['uploaded'])
    assert all(extracted['metadata'][k]==v for k,v in fields.items())
    assert extracted['metadataExtraction']['evidence']['doi']['page']==1
    payload = json.dumps(sent)
    assert len(sent)==1 and 'Evidence Based Mobility' in payload
    assert 'UNRELATED-PRIVATE-MARKER' not in payload and 'source.pdf' not in payload
    assert sent[0]['format']==chat.LIBRARY_METADATA_SCHEMA
    # Reads, edits, collection filing, PDF opening and deletion never initiate AI.
    calls = len(sent)
    patch(result['uploaded'], {'notes':'PRIVATE-LIBRARY-NOTE','author':'Manual author','label':'Manual title'})
    path = '/api/library/pdfs/' + extracted['file']
    response = c.get(path); response.close()
    assert len(sent)==calls
    # Retry fills only missing fields, never overwriting corrections or sending saved metadata.
    retry = c.post(path+'/metadata').json()
    assert wait(retry['job'])['status']=='done'
    assert item(result['uploaded'])['metadata']['author']=='Manual author'
    assert item(result['uploaded'])['metadata']['label']=='Manual title'
    assert 'PRIVATE-LIBRARY-NOTE' not in json.dumps(sent) and 'Manual author' not in json.dumps(sent)
    # Opt-out stores the file without calling AI. Manual extraction is available afterward.
    offline = upload(auto=False)
    assert offline['job'] is None and len(sent)==calls+1
    # A model failure retains uploaded bytes and all previously saved metadata, and is visible/retryable.
    with mock.patch('chat.ask', side_effect=OSError('Model unavailable')):
        failed = c.post(path+'/metadata').json()
        assert wait(failed['job'])['status']=='failed'
    assert item(result['uploaded'])['metadata']['author']=='Manual author'
    assert item(result['uploaded'])['metadataExtraction']['status']=='failed'
    assert (chat.USER_DATA/'library_files'/extracted['file']).exists()
    # Scanned/empty-text PDFs fail explicitly without a model call.
    blank = chat.pymupdf.open(); blank.new_page(); blank_pdf=blank.tobytes(); blank.close()
    calls = len(sent)
    scanned = upload(blank_pdf)
    assert wait(scanned['job'])['status']=='failed'
    assert 'OCR' in item(scanned['uploaded'])['metadataExtraction']['error'] and len(sent)==calls
    # Evidence/page/value validation rejects fabricated or unrelated values.
    pages = [{'page':1,'text':text}]
    bad = {k:{'value':v,'quote':v,'page':99} for k,v in fields.items()}
    assert chat.library_metadata_result(json.dumps(bad), pages)==({}, {})
    bad['label']={'value':'Invented title','quote':'Evidence Based Mobility','page':1}
    bad['year']={'value':'2026','quote':'This quote does not exist','page':1}
    assert chat.library_metadata_result(json.dumps(bad), pages)==({}, {})
    try: chat.library_metadata_result('[]', pages)
    except ValueError: pass
    else: raise AssertionError('Invalid model JSON accepted')
    # Exact request budget, including JSON escapes, respects the configured context window.
    with mock.patch('chat.input_budget', return_value=700):
        pages = chat.library_metadata_input(pdf)
        assert len(json.dumps({'pages':pages},ensure_ascii=False).encode()) <= 700
    # Concurrent edits survive, duplicate requests reuse the job, and deleted files cannot be resurrected.
    for delete in (False, True):
        offline = upload(auto=False); iid=offline['uploaded']; entry=item(iid)
        endpoint='/api/library/pdfs/'+entry['file']
        entered, release=threading.Event(),threading.Event()
        def held(*args):
            entered.set(); assert release.wait(5); return json.dumps(reply)
        with mock.patch('chat.ask', held):
            pending=c.post(endpoint+'/metadata').json()
            assert entered.wait(5)
            same=c.post(endpoint+'/metadata').json()
            assert same['job']['id']==pending['job']['id']
            if delete: assert c.delete(endpoint).status_code==200
            else: patch(iid, {'author':'Edited while AI ran','tags':['local-tag']})
            release.set(); status=wait(pending['job'])['status']
            if delete:
                assert status=='failed'
                assert not any(it['id']==iid for it in c.get('/api/library?organize=1').json()['items'])
            else:
                assert status=='done' and item(iid)['metadata']['author']=='Edited while AI ran'
                assert item(iid)['metadata']['tags']==['local-tag']
    # Persisted in-progress state after a restart is readable and explicitly retryable without auto-starting AI.
    index=chat.USER_DATA/'library_files.json'
    records=json.loads(index.read_text()); records[0]['metadataExtraction']={'status':'running','job':'lost-job'}
    chat.save(index, records)
    assert item(records[0]['id'])['metadataExtraction']['status']=='interrupted'
    assert c.post('/api/library/pdfs/'+str(uuid.uuid4())+'/metadata').status_code==404
csrf=Client(HTTP_HOST='127.0.0.1',enforce_csrf_checks=True)
assert csrf.post(path+'/metadata').status_code==403
print('Library AI metadata: automatic extraction, evidence validation, input boundaries, opt-out, retries, failures, concurrency, deletion, context budget, restart and CSRF passed.')
root.cleanup()
