"""Run: python test_daystreaks.py. Tests use temporary storage and block model access."""
import json
import os
import tempfile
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

marker = 'PRIVATE-DAYSTREAK-SHOULD-NEVER-REACH-AI'
with mock.patch('chat.ask', side_effect=AssertionError('Daystreak called AI')), \
     mock.patch('chat.embed', side_effect=AssertionError('Daystreak called embeddings')), \
     mock.patch('chat.urllib.request.urlopen', side_effect=AssertionError('Daystreak used model HTTP')), \
     mock.patch('chat.subprocess.run', side_effect=AssertionError('Daystreak called graph extraction')):
    assert c.get('/api/daystreaks').json() == []
    r = send('/api/daystreaks', {'title': marker, 'since': '2020-02-29', 'today': '2026-10-25'})
    assert r.status_code == 201, r.content
    entry = r.json()
    url = '/api/daystreaks/' + entry['id']
    assert c.get(url).json()['since'] == '2020-02-29'
    assert json.loads((chat.USER_DATA / 'daystreaks.json').read_text())[0]['title'] == marker
    assert not (chat.USER_DATA / 'todos.json').exists()
    assert not (chat.USER_DATA / 'calendar.json').exists()
    r = send(url, {'title': marker + '-edited', 'since': '2026-10-25', 'today': '2026-10-25'}, 'patch')
    assert r.status_code == 200 and r.json()['createdAt'] == entry['createdAt']
    for bad in [[], {'title': ''}, {'title': 5}, {'since': '2026-02-30'}, {'since': 1},
                {'since': '2026-10-26', 'today': '2026-10-25'}, {'since': '2026-1-1'}]:
        assert send(url, bad, 'patch').status_code == 400, bad
    assert send('/api/daystreaks', '{').status_code == 400
    assert c.patch('/api/daystreaks').status_code == 405
    assert send(url, {'title': 'wrong method'}).status_code == 405
    assert c.get('/api/todos').json() == []
    assert c.get('/api/calendar').json() == []
    # Counters alone must not trigger a model call for the weekly briefing.
    r = send('/api/todos/weekly-summary', {'today': '2026-10-26'})
    assert r.status_code == 200 and r.json()['taskCount'] == 0

# Counter data must not leak into the weekly prompt, even alongside ordinary tasks.
send('/api/todos', {'title': 'Ordinary task', 'deadline': '2026-11-03'})
with mock.patch('chat.ask', return_value='Start with Ordinary task.') as ask:
    summary = send('/api/todos/weekly-summary', {'today': '2026-11-02'})
    assert summary.status_code == 200 and summary.json()['taskCount'] == 1
    instructions, payload = ask.call_args.args
    assert marker not in instructions + payload and entry['id'] not in payload
    assert 'daystreak' not in payload.lower()
    assert len(json.loads(payload)['tasks']) == 1
    assert ask.call_count == 1
# Explicit manual regeneration also uses only ordinary tasks.
with mock.patch('chat.ask', return_value='Manually reviewed ordinary tasks.') as ask:
    summary = send('/api/todos/weekly-summary', {'today': '2026-11-02', 'regenerate': True})
    assert summary.status_code == 200
    instructions, payload = ask.call_args.args
    assert marker not in instructions + payload and entry['id'] not in payload
    assert 'daystreak' not in payload.lower()
    assert len(json.loads(payload)['tasks']) == 1
    assert ask.call_count == 1
# Edits to counters must not regenerate a weekly summary.
with mock.patch('chat.ask', side_effect=AssertionError('Counter changed weekly cache')):
    assert send(url, {'title': marker + '-again', 'today': '2026-11-02'}, 'patch').status_code == 200
    assert send('/api/todos/weekly-summary', {'today': '2026-11-03'}).json() == summary.json()
    assert c.delete(url).status_code == 200
    assert c.get('/api/daystreaks').json() == []
    assert c.delete(url).status_code == 404
csrf = Client(HTTP_HOST='127.0.0.1', enforce_csrf_checks=True)
assert csrf.post('/api/daystreaks', {'title': 'blocked'}, content_type='application/json').status_code == 403
print('Daystreak CRUD, validation, persistence, AI isolation, weekly cache, and CSRF checks passed.')
