"""Run: python test_todos.py. No Ollama needed; all data uses temporary storage."""
import json
import os
import tempfile
from pathlib import Path

os.environ['DATA_DIR'] = tempfile.mkdtemp()
os.environ['CHAT_DIR'] = tempfile.mkdtemp()
import chat
import django

django.setup()
from django.test import Client

client = Client(HTTP_HOST='127.0.0.1')

def send(path, data, method='post'):
    return getattr(client, method)(path, data, content_type='application/json')

assert client.get('/api/todos').json() == []
body = dict(title='Plan research', notes='<script>text only</script>', status='scheduled',
            when='2026-10-26', deadline='2026-10-30', evening=True, project='Paper', area='Work',
            tags=['writing', 'writing', 'research'], checklist=[{'text': 'Outline', 'done': False}])
r = send('/api/todos', body)
assert r.status_code == 201, r.content
task = r.json()
url = '/api/todos/' + task['id']
assert task['tags'] == ['writing', 'research']
assert client.get(url).json()['project'] == 'Paper'
assert json.loads((chat.USER_DATA / 'todos.json').read_text())[0]['notes'] == body['notes']
assert send('/api/todos', {'title': 'Second task'}).status_code == 201
r = send(url, {'completed': True, 'checklist': [{'text': 'Outline', 'done': True}]}, 'patch')
assert r.status_code == 200 and r.json()['completedAt']
assert r.json()['checklist'][0]['done']
assert client.get('/api/todos').json()[0]['id'] == task['id']
r = send(url, {'completed': False}, 'patch')
assert r.json()['completedAt'] is None and r.json()['notes'] == body['notes']
assert client.delete(url).json()['trashed'] is True
assert send(url, {'trashed': False}, 'patch').json()['trashed'] is False
assert send(url, {'status': 'anytime'}, 'patch').json()['when'] == ''
for bad in [[], {'title': ''}, {'status': 'invalid'}, {'completed': 'yes'}, {'tags': 'bad'},
            {'tags': [1]}, {'checklist': [{'text': 'a', 'done': 'yes'}]},
            {'deadline': '2026-02-30'}, {'deadline': 4}, {'notes': 7},
            {'status': 'scheduled', 'when': ''}, {'when': '2026-1-1'}]:
    r = send(url, bad, 'patch')
    assert r.status_code == 400, (bad, r.status_code, r.content)
assert send('/api/todos', '{').status_code == 400
assert client.patch('/api/todos').status_code == 405
assert send(url, {'title': 'bad'}).status_code == 405
assert client.get('/api/todos/00000000-0000-0000-0000-000000000000').status_code == 404
assert client.get('/icons/todo.svg').status_code == 200
csrf_client = Client(HTTP_HOST='127.0.0.1', enforce_csrf_checks=True)
assert csrf_client.post('/api/todos', {'title': 'blocked'}, content_type='application/json').status_code == 403
print('To-do persistence, editing, completion, restore, validation, and CSRF checks passed.')

# A weekly snapshot survives task edits, page reloads, and concurrent readers.
from unittest import mock
summary_url = '/api/todos/weekly-summary'
with mock.patch('chat.ask', return_value='**Plan research** is first: deadline October 30.') as ask:
    summary = send(summary_url, {'today': '2026-10-26'})
    assert summary.status_code == 200, summary.content
    cached = summary.json()
    assert cached['week'] == '2026-10-26'
    assert cached['through'] == '2026-11-01'
    assert cached['nextRefresh'] == '2026-11-02'
    assert ask.call_count == 1
    prompt_data = json.loads(ask.call_args.args[1])
    assert len(prompt_data['tasks']) == 2
    send(url, {'title': 'Changed midweek'}, 'patch')
    assert send(summary_url, {'today': '2026-11-01'}).json() == cached
    assert ask.call_count == 1
    assert json.loads((chat.USER_DATA / 'todo-weekly-summary.json').read_text()) == cached
with mock.patch('chat.ask', side_effect=OSError('offline')):
    assert send(summary_url, {'today': '2026-11-02'}).status_code == 502
    assert json.loads((chat.USER_DATA / 'todo-weekly-summary.json').read_text()) == cached
with mock.patch('chat.ask', return_value='A new weekly review.') as ask:
    newer = send(summary_url, {'today': '2026-11-02'}).json()
    assert newer['week'] == '2026-11-02' and newer['text'] != cached['text']
    assert ask.call_count == 1
# Manual refresh replaces this week's cache using the latest eligible tasks.
send(url, {'title': 'Latest task for manual review'}, 'patch')
with mock.patch('chat.ask', return_value='Manually regenerated priorities.') as ask:
    manual = send(summary_url, {'today': '2026-11-03', 'regenerate': True})
    assert manual.status_code == 200
    refreshed = manual.json()
    assert refreshed['text'] == 'Manually regenerated priorities.'
    assert refreshed['nextRefresh'] == newer['nextRefresh']
    assert refreshed['week'] == newer['week']
    assert any(t['title'] == 'Latest task for manual review' for t in json.loads(ask.call_args.args[1])['tasks'])
    assert send(summary_url, {'today': '2026-11-04'}).json() == refreshed
    assert ask.call_count == 1
for failed_result in [OSError('offline'), '']:
    with mock.patch('chat.ask', **({'side_effect': failed_result} if isinstance(failed_result, Exception) else {'return_value': failed_result})):
        assert send(summary_url, {'today': '2026-11-04', 'regenerate': True}).status_code == 502
        assert json.loads((chat.USER_DATA / 'todo-weekly-summary.json').read_text()) == refreshed
for value in ['true', 1, None, []]:
    assert send(summary_url, {'today': '2026-11-04', 'regenerate': value}).status_code == 400
assert csrf_client.post(summary_url, {'today': '2026-11-04', 'regenerate': True}, content_type='application/json').status_code == 403
for bad in [[], {}, {'today': '2026-02-30'}, {'today': '2026-1-1'}, {'today': 1}]:
    assert send(summary_url, bad).status_code == 400
assert client.get(summary_url).status_code == 405
assert csrf_client.post(summary_url, {'today': '2026-11-02'}, content_type='application/json').status_code == 403
for task in client.get('/api/todos').json():
    send('/api/todos/' + task['id'], {'completed': True}, 'patch')
with mock.patch('chat.ask') as ask:
    empty = send(summary_url, {'today': '2026-11-09'}).json()
    assert empty['taskCount'] == 0 and 'No active' in empty['text']
    ask.assert_not_called()
# Budgeted by context size, not task count: 150 valid tasks of maximum notes and checklists in Chinese (about 5 MB)
# are shortlisted part by part, and every model call fits the configured context window with room for the reply.
for i in range(150):
    assert send('/api/todos', {'title': f'Big task {i}', 'notes': '研究' * 600, 'deadline': '2026-11-20',
                               'checklist': [{'text': '笔记' * 250, 'done': False}] * 20}).status_code == 201
calls = []
def model(instructions, text, schema=None):
    calls.append((instructions, text))
    return 'Final briefing.' if instructions == chat.TODO_WEEKLY_PROMPT else '- Big task: due 2026-11-20, urgent'
with mock.patch('chat.ask', model):
    staged = send(summary_url, {'today': '2026-11-16'}).json()
assert staged['text'] == 'Final briefing.' and staged['includedTaskCount'] == 150, staged
window = (chat.CONTEXT_TOKENS - chat.OUTPUT_RESERVE) * 3  # the app's cautious estimate: 3 UTF-8 bytes a token
assert all(len(i.encode()) + len(t.encode()) <= window for i, t in calls), max(len(t.encode()) for _, t in calls)
parts = [json.loads(t)['items'] for i, t in calls if i == chat.TODO_SHORTLIST_PROMPT]
assert len(parts) > 1 and sorted(x['title'] for p in parts for x in p) == sorted(f'Big task {i}' for i in range(150))
final = json.loads(calls[-1][1])
assert calls[-1][0] == chat.TODO_WEEKLY_PROMPT and len(final['shortlists']) == len(parts) and 'tasks' not in final
print('Weekly summary caching, Monday rollover, model failure, empty-task, context budget and CSRF checks passed.')
