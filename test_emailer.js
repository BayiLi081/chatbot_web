// Run: node test_emailer.js (no server required).
// Leaving an unsaved Emailer chat deletes it once; saved Emailer chats, normal chats and unsent chats are kept.
const fs = require('node:fs');
const vm = require('node:vm');
const assert = require('node:assert/strict');
const source = fs.readFileSync(__dirname + '/index.html', 'utf8');
const code = source.slice(source.indexOf('let currentEmailer'), source.indexOf("addEventListener('pagehide'"));
const calls = [];
const context = vm.createContext({csrf: 't', localStorage: {getItem: () => { throw Error('blocked'); }},
  fetch: (url, opts) => { calls.push([url, opts.method, opts.keepalive]); return Promise.resolve(); }});
vm.runInContext('var chatId = null;\n' + code, context);
const run = s => vm.runInContext(s, context);

run("chatId = 'a'; currentEmailer = true; emailerSaved = false; leaveEmailer(); leaveEmailer();");
assert.deepEqual(calls, [['/api/chats/a', 'DELETE', true]], 'an unsaved Emailer chat is deleted once, even on page close');
assert.equal(run('chatId'), null, 'later messages must not go to the deleted chat');
assert.equal(run('currentEmailer'), false, 'the next view must not inherit Emailer mode');
run("chatId = 'b'; currentEmailer = true; emailerSaved = true; leaveEmailer();");
assert.equal(run('chatId'), 'b');
run("chatId = 'c'; currentEmailer = false; emailerSaved = false; leaveEmailer();");
run("chatId = null; currentEmailer = true; emailerSaved = false; leaveEmailer();");
assert.equal(calls.length, 1, 'saved Emailer chats, normal chats and unsent chats are never deleted');
assert.equal(run('emailerName()'), '', 'blocked storage just leaves the name box empty');
console.log('Emailer leave-and-delete checks passed.');
