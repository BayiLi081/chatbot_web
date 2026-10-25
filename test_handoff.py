"""Run: python test_handoff.py. No model or external service is contacted."""
import json
import os
import tempfile
import uuid
from unittest import mock

os.environ['DATA_DIR'] = tempfile.mkdtemp()
os.environ['CHAT_DIR'] = tempfile.mkdtemp()
import chat
import django

django.setup()
from django.test import Client
c = Client(HTTP_HOST='127.0.0.1')
cid = uuid.uuid4()
f = chat.CHATS / f'{cid}.json'
url = f'/api/chats/{cid}/handoff'
messages = [
    {'role': 'user', 'content': 'Help me compare methods.', 'files': [{'name': 'research.txt', 'text': 'RAW-ATTACHMENT-SECRET'}], 'images': ['IMAGE-BINARY-SECRET']},
    {'role': 'tool', 'content': 'TOOL-INSTRUCTIONS-SECRET', 'tool_name': 'load_skill'},
    {'role': 'assistant', 'content': 'A tentative comparison.', 'thinking': 'HIDDEN-THINKING-SECRET'},
    {'role': 'user', 'content': 'Which is more reliable?', 'evidence': [{'name': 'Paper.pdf', 'page': 3, 'text': 'A small source excerpt.'}, {'text': 'DROPPED-SOURCE-SECRET', 'dropped': True}]},
    {'role': 'assistant', 'content': 'The answer needs verification.'},
]
original = {'title': 'Methods', 'messages': messages}
chat.save(f, original)
chat.USER_DATA.mkdir(parents=True, exist_ok=True)
for name in ['daystreaks.json', 'todos.json', 'calendar.json']:
    (chat.USER_DATA / name).write_text('OTHER-STORE-SECRET')

def post(body):
    return c.post(url, body, content_type='application/json')

with mock.patch('chat.ask', return_value=json.dumps({'prompt': '## Goal\nCompare methods with better evidence.', 'notes': 'Notes should not be copied.'})) as ask, \
     mock.patch('chat.embed', side_effect=AssertionError('No embedding call')), \
     mock.patch('chat.urllib.request.urlopen', side_effect=AssertionError('No external call')):
    r = post({'focus': 'Give concrete evidence.'})
    assert r.status_code == 200, r.content
    assert r.json()['prompt'].startswith('## Goal')
    assert r.json()['notes'] == 'Notes should not be copied.'
    assert 'Notes should not be copied.' not in r.json()['prompt']
    instructions, payload, schema = ask.call_args.args
    context = json.loads(payload)
    assert context['latestQuestion'] == 'Which is more reliable?'
    assert context['latestAnswer'] == 'The answer needs verification.'
    assert context['improvementRequest'] == 'Give concrete evidence.'
    assert context['sourceExcerpts'][0]['page'] == 3
    assert 'research.txt' in payload and 'imageCount' in payload
    for secret in ['RAW-ATTACHMENT-SECRET', 'IMAGE-BINARY-SECRET', 'TOOL-INSTRUCTIONS-SECRET', 'HIDDEN-THINKING-SECRET', 'DROPPED-SOURCE-SECRET', 'OTHER-STORE-SECRET']:
        assert secret not in payload, secret
    assert json.loads(f.read_text()) == original
for bad in [[], {'focus': 1}, {'focus': 'x' * 2001}]:
    assert post(bad).status_code == 400
assert c.post(url, '{', content_type='application/json').status_code == 400
assert c.get(url).status_code == 405
assert c.post(f'/api/chats/{uuid.uuid4()}/handoff', {}, content_type='application/json').status_code == 404
lock = chat.SEND_LOCKS.setdefault(cid, chat.threading.Lock())
lock.acquire()
try:
    assert post({}).status_code == 409
finally:
    lock.release()
for result in ['', OSError('offline')]:
    with mock.patch('chat.ask', **({'side_effect': result} if isinstance(result, Exception) else {'return_value': result})):
        assert post({}).status_code == 502
        assert json.loads(f.read_text()) == original
# Large histories and attachment names cannot grow the model payload without bounds.
large = {'messages': [{'role': 'user' if i % 2 else 'assistant', 'content': 'x' * 20000,
                      'files': [{'name': 'y' * 1000, 'text': 'never include'}] * 100} for i in range(200)]}
context = chat.handoff_context(large, '')
assert context['contextShortened'] is True
assert len(json.dumps(context)) < 55000
# Compacted chats use the compacted context; obsolete messages are excluded.
compacted = chat.handoff_context({'messages': messages + [{'role': 'compact', 'content': 'Compact summary'}, {'role': 'user', 'content': 'Continue from the summary'}]}, '')
assert 'RAW-ATTACHMENT-SECRET' not in json.dumps(compacted)
assert compacted['conversation'][0]['content'].startswith(chat.COMPACT_NOTE)
csrf = Client(HTTP_HOST='127.0.0.1', enforce_csrf_checks=True)
assert csrf.post(url, {}, content_type='application/json').status_code == 403
print('Handoff context, input bounds, AI isolation, unchanged chat, errors, lock, and CSRF checks passed.')

# Regression: introductions and decorative separators must not enter the copied prompt.
wrapped = "这是一个为你准备的交接提示，你可以直接复制：\n\n***\n\n**1. What I am trying to achieve**\nEvaluate UF GeoAI.\n\n**2. Conversation summary**\nNeed current faculty information.\n\n***"
with mock.patch('chat.ask', return_value=json.dumps({'prompt': wrapped, 'notes': 'Check the dates before pasting.'})):
    result = post({}).json()
    assert result['prompt'].startswith('**1. What I am trying to achieve**')
    assert result['prompt'].endswith('Need current faculty information.')
    assert '这是一个' not in result['prompt'] and '这是一个' in result['notes']
    assert 'Check the dates' in result['notes'] and 'Check the dates' not in result['prompt']
assert chat.parse_handoff_result(json.dumps({'prompt': '```markdown\n1. Goal\nTask\n```', 'notes': ''}))['prompt'] == '1. Goal\nTask'
for bad in ['not json', '[]', '{"prompt": 5, "notes": ""}', '{"prompt": "", "notes": "explanation only"}']:
    with mock.patch('chat.ask', return_value=bad):
        assert post({}).status_code == 502
print('Prompt-only copy boundaries, separate notes, and model-wrapper regression checks passed.')
