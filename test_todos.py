"""Run: python test_todos.py. No Ollama needed; all data uses temporary storage."""
import json
import os
import tempfile
from pathlib import Path
from unittest import mock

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
progress_marker = 'Collected two source quotes; outline is in progress.'
body = dict(title='Plan research', notes='<script>text only</script>', progress=progress_marker, status='scheduled',
            when='2026-10-26', deadline='2026-10-30', evening=True, project='Paper', area='Work',
            tags=['writing', 'writing', 'research'], checklist=[{'text': 'Outline', 'done': False}])
r = send('/api/todos', body)
assert r.status_code == 201, r.content
task = r.json()
url = '/api/todos/' + task['id']
assert task['tags'] == ['writing', 'research']
assert task['progress'] == progress_marker
assert client.get(url).json()['project'] == 'Paper'
assert json.loads((chat.USER_DATA / 'todos.json').read_text())[0]['notes'] == body['notes']
second = send('/api/todos', {'title': 'Second task'})
assert second.status_code == 201
legacy_store = json.loads((chat.USER_DATA / 'todos.json').read_text())
legacy_store[-1].pop('progress')
(chat.USER_DATA / 'todos.json').write_text(json.dumps(legacy_store))
legacy_url = '/api/todos/' + second.json()['id']
assert client.get(legacy_url).json()['progress'] == ''
assert next(t for t in client.get('/api/todos').json() if t['id'] == second.json()['id'])['progress'] == ''
r = send(legacy_url, {'title': 'Second task updated'}, 'patch')
assert r.status_code == 200 and r.json()['progress'] == ''
r = send(url, {'completed': True, 'checklist': [{'text': 'Outline', 'done': True}]}, 'patch')
assert r.status_code == 200 and r.json()['completedAt']
assert r.json()['checklist'][0]['done']
assert r.json()['progress'] == progress_marker
assert client.get('/api/todos').json()[0]['id'] == task['id']
r = send(url, {'completed': False}, 'patch')
assert r.json()['completedAt'] is None and r.json()['notes'] == body['notes']
assert client.delete(url).json()['trashed'] is True
assert send(url, {'trashed': False}, 'patch').json()['trashed'] is False
assert send(url, {'status': 'anytime'}, 'patch').json()['when'] == ''
for bad in [[], {'title': ''}, {'status': 'invalid'}, {'completed': 'yes'}, {'tags': 'bad'},
            {'tags': [1]}, {'checklist': [{'text': 'a', 'done': 'yes'}]},
            {'deadline': '2026-02-30'}, {'deadline': 4}, {'notes': 7},
            {'progress': 7},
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

# Natural-language drafting sends only the typed description and browser-local date; it does not save the draft.
description = 'Prepare the research slides by Friday, ask Mei to review them'
daystreak_marker = 'PRIVATE-DAYSTREAK-MUST-NOT-REACH-TO-DO-DRAFT'
assert send('/api/daystreaks', {'title': daystreak_marker, 'since': '2020-02-29'}).status_code == 201
tasks_before_draft = client.get('/api/todos').json()
draft = dict(title='Prepare the research slides', notes='', status='inbox', when='',
             deadline='2026-11-13', evening=False, project='Research', area='', tags=['slides'],
             checklist=[{'text': 'Ask Mei to review the slides', 'done': False}])
with mock.patch('chat.ask', return_value=json.dumps(draft)) as ask:
    response = send('/api/todos/draft', {'text': description, 'today': '2026-11-10'})
    assert response.status_code == 200 and response.json() == draft, response.content
    assert ask.call_args.args[1] == description
    assert 'Today is 2026-11-10' in ask.call_args.args[0]
    assert daystreak_marker not in ask.call_args.args[0] + ask.call_args.args[1]
    assert ask.call_args.args[2] == chat.TODO_DRAFT_SCHEMA
assert client.get('/api/todos').json() == tasks_before_draft
for bad in [[], {}, {'text': ' '}, {'text': 'x', 'today': '2026-1-1'}, {'text': 'x', 'today': '2026-02-30'},
            {'text': 'x' * 2001, 'today': '2026-11-10'}]:
    assert send('/api/todos/draft', bad).status_code == 400, bad
with mock.patch('chat.ask', return_value='[]'):
    assert send('/api/todos/draft', {'text': 'Do something', 'today': '2026-11-10'}).status_code == 502
for fail in (OSError('offline'), ValueError('bad json')):
    with mock.patch('chat.ask', side_effect=fail):
        assert send('/api/todos/draft', {'text': 'Do something', 'today': '2026-11-10'}).status_code == 502
assert csrf_client.post('/api/todos/draft', {'text': 'blocked', 'today': '2026-11-10'},
                        content_type='application/json').status_code == 403

# Progress drafting sends only the typed text and active tasks' titles and projects (never notes, checklists, existing
# progress or Daystreaks), keeps only entries for listed tasks, and saves nothing: the browser applies approved rows.
progress_url = '/api/todos/progress-draft'
said = 'Finished the outline and found two sources for the research plan.'
tasks_before_progress = client.get('/api/todos').json()
reply = {'updates': [{'task': 1, 'progress': 'Finished the outline.'}, {'task': 1, 'progress': 'Found two sources.'},
                     {'task': 99, 'progress': 'Not a listed task.'}, {'task': True, 'progress': 'A boolean.'},
                     {'task': 2, 'progress': ' '}, 'junk']}
with mock.patch('chat.ask', return_value=json.dumps(reply)) as ask:
    r = send(progress_url, {'text': said})
    assert r.status_code == 200, r.content
    sent = ask.call_args.args[1]
    assert json.loads(sent)['description'] == said and ask.call_args.args[2] == chat.TODO_PROGRESS_SCHEMA
    assert [set(t) for t in json.loads(sent)['tasks']] == [{'n', 'title', 'project'}] * 2
    for private in (progress_marker, body['notes'], daystreak_marker, 'checklist'):
        assert private not in sent + ask.call_args.args[0], private
assert r.json() == {'updates': [{'id': task['id'], 'title': 'Plan research', 'project': 'Paper',
                                 'progress': 'Finished the outline.\nFound two sources.'}],
                    'taskCount': 2, 'includedTaskCount': 2}, r.json()
assert client.get('/api/todos').json() == tasks_before_progress
# a list longer than the context window sends the dated tasks that fit
with mock.patch('chat.input_budget', return_value=len(said.encode()) + 160), \
        mock.patch('chat.ask', return_value='{"updates": [{"task": 2, "progress": "Unlisted."}]}') as ask:
    r = send(progress_url, {'text': said}).json()
    assert len(json.loads(ask.call_args.args[1])['tasks']) == 1 and r['includedTaskCount'] == 1 and r['updates'] == []
for bad in [[], {}, {'text': ' '}, {'text': 5}, {'text': 'x' * 4001}]:
    assert send(progress_url, bad).status_code == 400, bad
for kwargs in ({'side_effect': OSError('offline')}, {'return_value': 'not json'}, {'return_value': '[]'},
               {'return_value': '{"updates": 3}'}):
    with mock.patch('chat.ask', **kwargs):
        assert send(progress_url, {'text': said}).status_code == 502, kwargs
assert client.get(progress_url).status_code == 405
assert csrf_client.post(progress_url, {'text': said}, content_type='application/json').status_code == 403
print('Progress drafting allowlist, task matching, context budget, validation and CSRF checks passed.')

# A weekly snapshot survives task edits, page reloads, and concurrent readers.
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
    # progress is now part of the briefing, so Regenerate reflects work recorded there
    assert next(t for t in prompt_data['tasks'] if t['title'] == 'Plan research')['progress'] == progress_marker
    assert 'progress' in ask.call_args.args[0] and daystreak_marker not in ask.call_args.args[1]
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
send(url, {'title': 'Latest task for manual review', 'progress': 'old ' * 400 + 'NEWEST entry'}, 'patch')
with mock.patch('chat.ask', return_value='Manually regenerated priorities.') as ask:
    manual = send(summary_url, {'today': '2026-11-03', 'regenerate': True})
    assert manual.status_code == 200
    refreshed = manual.json()
    assert refreshed['text'] == 'Manually regenerated priorities.'
    assert refreshed['nextRefresh'] == newer['nextRefresh']
    assert refreshed['week'] == newer['week']
    latest = next(t for t in json.loads(ask.call_args.args[1])['tasks'] if t['title'] == 'Latest task for manual review')
    assert len(latest['progress']) == 1000 and latest['progress'].endswith('NEWEST entry')  # the newest end is kept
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
    assert send(progress_url, {'text': said}).status_code == 400  # nothing to update: no AI call
    ask.assert_not_called()
# Budgeted by context size, not task count: 150 valid tasks of maximum notes and checklists in Chinese (about 5 MB)
# are shortlisted part by part, and every model call fits the configured context window with room for the reply.
for i in range(150):
    assert send('/api/todos', {'title': f'Big task {i}', 'notes': '研究' * 600, 'progress': '进展' * 600 + '最新', 'deadline': '2026-11-20',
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
