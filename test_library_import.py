"""Run: python test_library_import.py. Import original Library PDFs; isolate stores and fake model calls."""
import json
import os
import tempfile
import time
import threading
import uuid
from pathlib import Path
from unittest import mock
import numpy as np

root=tempfile.TemporaryDirectory()
for key, folder in [('DATA_DIR',''),('CHAT_DIR','chats'),('PROJECT_DIR','projects'),('WRITING_DIR','writing'),('SKILLS_DIR','skills')]:
    os.environ[key]=str(Path(root.name)/folder)
import chat, django
django.setup()
from django.test import Client
from django.core.files.uploadedfile import SimpleUploadedFile
c=Client(HTTP_HOST='127.0.0.1')
def post(url, body): return c.post(url, body, content_type='application/json')
def wait(response):
    assert response.status_code==202,response.content
    job=response.json()
    until=time.monotonic()+8
    while time.monotonic()<until:
        state=c.get('/api/jobs/'+job['id']).json()
        if state['status']!='running': return state
        time.sleep(.01)
    raise AssertionError('Import job timed out')
def hub(name,kind='hub'): return post('/api/projects',{'name':name,'kind':kind}).json()['id']
def upload(extra=''):  # extra text makes a different PDF; without it the bytes repeat
    doc=chat.pymupdf.open();doc.new_page().insert_text((72,72),'ORIGINAL-PAPER-TEXT\nStreet view mobility methods and findings.'+extra)
    pdf=doc.tobytes();doc.close()
    response=c.post('/api/library/pdfs?metadata=0',{'file':SimpleUploadedFile('Original.pdf',pdf)})
    assert response.status_code==201,response.content
    item=next(i for i in response.json()['items'] if i['id']==response.json()['uploaded'])
    return item,pdf
source,pdf=upload()
collection=post('/api/library/collections',{'name':'PRIVATE-COLLECTION'}).json()['collections'][0]['id']
assert c.patch('/api/library/items', {'ids':[source['id']], 'changes':{'addCollections':[collection],
    'label':'PRIVATE-LIBRARY-TITLE','notes':'PRIVATE-LIBRARY-NOTE','tags':['PRIVATE-TAG'],'author':'PRIVATE-AUTHOR'}},content_type='application/json').status_code==200
for name in ('notes','daystreaks','todos','calendar'):
    (chat.USER_DATA/(name+'.json')).write_text('UNRELATED-PRIVATE-STORE')
seen=[]
def ask(prompt,text,schema=None):
    seen.append(('ask',prompt,text))
    return '# Paper overview\n\nORIGINAL-PAPER-TEXT' if prompt=='OVERVIEW-INSTRUCTIONS' else 'Renamed original.pdf'
def embed(texts):
    seen.extend(('embed','',text) for text in texts)
    return np.array([[1.,0.,0.] for _ in texts])
original_read=Path.read_text
# The import endpoint and its processing must not even read library.json or unrelated app stores.
def read_guard(path,*a,**kw):
    assert path.name not in {'library.json','notes.json','daystreaks.json','todos.json','calendar.json'},path
    return original_read(path,*a,**kw)
with mock.patch('chat.ask',ask),mock.patch('chat.embed',embed), \
     mock.patch('chat.load_skills',return_value={'paper-overview':{'body':'OVERVIEW-INSTRUCTIONS'}}), \
     mock.patch('chat.subprocess.run',side_effect=AssertionError('Import built graph automatically')):
    target=hub('Destination')
    with mock.patch.object(Path,'read_text',read_guard):
        job=wait(post('/api/projects/'+target+'/docs/copy',{'library_file':source['file']}))
    assert job['status']=='done',job
    entry=job['result'];dest=chat.project_dir(target)
    assert entry['name']=='Renamed original.pdf' and entry['library_file']==source['file']
    assert entry['embedded'] and entry['overview']
    assert (dest/(entry['id']+'.pdf')).read_bytes()==pdf
    assert json.loads((dest/(entry['id']+'.json')).read_text())[0]['text'].startswith('ORIGINAL-PAPER-TEXT')
    assert (dest/(entry['id']+'.npy')).exists()
    assert (chat.USER_DATA/'library_files'/source['file']).read_bytes()==pdf
    assert post('/api/projects/'+target+'/docs/copy',{'library_file':source['file']}).status_code==409
    # A second paper invokes the hub topic check against the first; Library metadata stays excluded.
    other,_=upload()
    with mock.patch.object(Path,'read_text',read_guard):
        second=wait(post('/api/projects/'+target+'/docs/copy',{'library_file':other['file']}))
    assert second['status']=='done' and second['result']['topic']
    assert any(kind=='embed' for kind,_,_ in seen) and any(kind=='ask' for kind,_,_ in seen)
    inputs=json.dumps(seen)
    for marker in ('PRIVATE-COLLECTION','PRIVATE-LIBRARY-TITLE','PRIVATE-LIBRARY-NOTE','PRIVATE-TAG','PRIVATE-AUTHOR','UNRELATED-PRIVATE-STORE'):
        assert marker not in inputs,marker
    # Existing processed copies keep the reuse path and make no chat-model calls.
    destination=hub('Reuse')
    with mock.patch('chat.ask',side_effect=AssertionError('Processed copy called chat model')):
        copied=wait(post('/api/projects/'+destination+'/docs/copy',{'project':target,'doc':entry['id']}))
    assert copied['status']=='done' and copied['result']['overview']==entry['overview']
    # Model/embedding outages preserve a searchable keyword-only copy and leave the original untouched.
    offline=hub('Offline','project')
    fresh,_=upload(' Not indexed anywhere yet.')
    with mock.patch('chat.ask',side_effect=OSError('offline')),mock.patch('chat.embed',side_effect=OSError('offline')):
        fallback=wait(post('/api/projects/'+offline+'/docs/copy',{'library_file':fresh['file']}))
        # an already indexed PDF needs no model: its passages, embeddings and overview are reused, stored once
        reused=wait(post('/api/projects/'+offline+'/docs/copy',{'library_file':source['file']}))
    assert reused['status']=='done' and reused['result']['embedded'] and 'warning' not in reused['result']
    assert reused['result']['overview']==entry['overview'] and reused['result']['library_file']==source['file']
    for suffix in ('.pdf','.json','.npy'):
        assert os.path.samefile(chat.project_dir(offline)/(reused['result']['id']+suffix),dest/(entry['id']+suffix))
    assert os.path.samefile(dest/(entry['id']+'.pdf'),chat.USER_DATA/'library_files'/source['file'])
    assert fallback['status']=='done' and not fallback['result']['embedded']
    assert 'Keyword search only' in fallback['result']['warning']
    # Limit checks happen both on submission and commit, preventing concurrent duplicate imports and cap overruns.
    with mock.patch('chat.MAX_PROJECT_PDFS',0):
        assert post('/api/projects/'+offline+'/docs/copy',{'library_file':other['file']}).status_code==400
    race=hub('Race','project')
    racing,_=upload(' Race copy.')  # not indexed yet, so it is processed and reaches the model
    gate,entered=threading.Event(),threading.Event()
    def hold(prompt,text,schema=None):
        entered.set();assert gate.wait(5);return 'Race paper'
    with mock.patch('chat.ask',hold):
        pending=post('/api/projects/'+race+'/docs/copy',{'library_file':racing['file']})
        assert entered.wait(5)
        meta=json.loads((chat.project_dir(race)/'project.json').read_text())
        meta['docs']=[{'id':'prior','name':'Prior.pdf','library_file':racing['file']}]
        chat.save(chat.project_dir(race)/'project.json',meta)
        gate.set();ended=wait(pending)
    assert ended['status']=='failed' and 'already added' in ended['error']
    assert list(chat.project_dir(race).glob('*.pdf'))==[], 'Failed commit left an orphan PDF'
    # Missing files and traversal-like IDs are rejected before any model work.
    for value in ('missing','../../notes',[],None):
        assert post('/api/projects/'+target+'/docs/copy',{'library_file':value}).status_code==404
    assert post('/api/projects/'+str(uuid.uuid4())+'/docs/copy',{'library_file':source['file']}).status_code==404
csrf=Client(HTTP_HOST='127.0.0.1',enforce_csrf_checks=True)
assert csrf.post('/api/projects/'+target+'/docs/copy',{'library_file':source['file']},content_type='application/json').status_code==403
print('Library import: direct PDFs, processing, topic checks, originals, metadata isolation, processed reuse, outages, duplicate/cap protection, validation and CSRF passed.')
root.cleanup()
