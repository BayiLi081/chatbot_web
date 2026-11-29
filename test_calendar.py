"""Run with the app environment: python test_calendar.py. Uses temporary storage."""
import os, tempfile, sys, json
os.environ['DATA_DIR']=tempfile.mkdtemp()
os.environ['CHAT_DIR']=tempfile.mkdtemp()
sys.path.insert(0, str(__import__("pathlib").Path(__file__).resolve().parent))
import chat, django
django.setup()
from django.test import Client
c=Client(HTTP_HOST='127.0.0.1')
e=dict(title='Meeting <script>',start='2026-10-25T09:00',end='2026-10-25T10:00',color='blue',allDay=False)
assert c.get('/api/calendar').json()==[]
r=c.post('/api/calendar',e,content_type='application/json'); assert r.status_code==201,r.content
id=r.json()['id']; url='/api/calendar/'+id
assert c.get('/api/calendar').json()[0]['title']==e['title']
assert c.put(url,{**e,'end':e['start']},content_type='application/json').status_code==400
assert c.post('/api/calendar','[]',content_type='application/json').status_code==400
assert c.post('/api/calendar','{',content_type='application/json').status_code==400
assert c.put(url,{**e,'allDay':True,'start':'2026-10-25','end':'2026-10-27'},content_type='application/json').status_code==200
assert json.loads((chat.USER_DATA/'calendar.json').read_text())[0]['allDay']
rule = dict(frequency='yearly', calendar='chinese', until='2030-10-25')
r = c.put(url, {**e, 'recurrence': rule}, content_type='application/json')
assert r.status_code == 200 and r.json()['recurrence'] == rule
assert c.get('/api/calendar').json()[0]['recurrence'] == rule
for invalid in [[], {'frequency': 'hourly'}, {'frequency': 'weekly', 'calendar': 'chinese'},
                {'frequency': 'yearly', 'calendar': 'unknown'}, {'until': '2020-01-01'}, {'until': 5}]:
    assert c.put(url, {**e, 'recurrence': invalid}, content_type='application/json').status_code == 400
assert c.get('/api/calendar').json()[0]['recurrence'] == rule
assert c.delete(url).status_code==200
assert c.delete(url).status_code==404
assert c.get('/api/calendar').json()==[]
assert c.get('/icons/calendar.svg').status_code==200
# Fill with AI: the model's JSON comes back as form fields, nothing is saved, and the browser's clock reaches the prompt
from unittest import mock
draft=dict(title='Lunch with Mei',allDay=False,start='2026-10-30T13:00',end='2026-10-30T14:00',location='Tiong Bahru',
           description='',repeat='none',repeatCalendar='gregorian',repeatUntil='')
with mock.patch('chat.ask',return_value=json.dumps({**draft,'extra':1})) as ask:
    r=c.post('/api/calendar/draft',{'text':'lunch with Mei next Fri 1pm at Tiong Bahru','now':'Sun Oct 25 2026 14:03'},content_type='application/json')
assert r.status_code==200 and r.json()==draft,r.content
assert 'Now is Sun Oct 25 2026 14:03.' in ask.call_args[0][0] and ask.call_args[0][2]==chat.EVENT_SCHEMA
assert c.get('/api/calendar').json()==[]
for bad in ({'text':' '},{},[]):
    assert c.post('/api/calendar/draft',bad,content_type='application/json').status_code==400
for fail in (OSError('down'),ValueError('bad json')):
    with mock.patch('chat.ask',side_effect=fail):
        assert c.post('/api/calendar/draft',{'text':'x'},content_type='application/json').status_code==502
with mock.patch('chat.ask',return_value='[]'):
    assert c.post('/api/calendar/draft',{'text':'x'},content_type='application/json').status_code==502
# Project calendars: an event may name a shared project, whose calendar then shows it; the shared list counts it
r=c.post('/api/calendar',dict(e,project='  PhD!  '),content_type='application/json')
assert r.status_code==201 and r.json()['project']=='PhD!',r.content
for bad in ('x'*121, 5):
    assert c.post('/api/calendar',dict(e,project=bad),content_type='application/json').status_code==400
assert c.post('/api/calendar',e,content_type='application/json').json()['project']==''  # All calendars only
assert {n['name']:n for n in c.get('/api/project-names').json()}['PhD!']=={'name':'PhD!','todos':0,'notes':0,'events':1}
c=Client(HTTP_HOST='127.0.0.1',enforce_csrf_checks=True)
assert c.post('/api/calendar',e,content_type='application/json').status_code==403
print('Calendar CRUD, persistence, validation, project calendars, icon and CSRF checks passed.')
