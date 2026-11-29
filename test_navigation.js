// Run: node test_navigation.js (no server required).
// Opening chat A, then B before A has loaded, must cancel A: its late response may not render over B.
const fs = require('node:fs');
const vm = require('node:vm');
const assert = require('node:assert/strict');
const source = fs.readFileSync(__dirname + '/index.html', 'utf8');
const helpers = source.slice(source.indexOf('let navController'), source.indexOf('function setView'));

// answers like the browser's fetch: slow URLs take longer, and an aborted signal rejects with AbortError
const fetch = (url, {signal}) => new Promise((resolve, reject) => {
  const timer = setTimeout(() => resolve(url.includes('missing')
    ? {ok: false, status: 404} : {ok: true, json: async () => ({url})}), url.includes('slow') ? 50 : 5);
  signal.addEventListener('abort', () => { clearTimeout(timer); reject(new DOMException('The user aborted a request.', 'AbortError')); });
});
let relocks = 0, inNotes = false;
let leaves = 0;
const context = {document: {querySelector: () => inNotes}, notesRelock: () => { relocks++; }, leaveEmailer: () => { leaves++; }, fetch, AbortController, DOMException, setTimeout, clearTimeout, errorOf: async res => `Request failed (${res.status})`};
vm.createContext(context);
vm.runInContext(helpers, context);

(async () => {
  const a = context.navigate(), slow = context.loadView('/api/chats/slow', a);
  const b = context.navigate(), fast = context.loadView('/api/chats/fast', b);
  assert.equal(await slow, null);  // cancelled: chat A renders nothing
  assert.ok(a.aborted && !b.aborted);
  assert.deepEqual(await fast, {url: '/api/chats/fast'});
  // a failure is reported only while its view is still the current one
  await assert.rejects(context.loadView('/api/chats/missing', context.navigate()), /Request failed \(404\)/);
  const gone = context.navigate(), late = context.loadView('/api/chats/missing', gone);
  context.navigate();
  assert.equal(await late, null);
  inNotes = true; context.navigate();
  assert.equal(relocks, 1, 'leaving Notes must relock protected projects');
  assert.equal(leaves, 6, 'every view switch must give an unsaved Emailer chat the chance to be deleted');
  inNotes = false;
  vm.runInContext("chatNotesLock = 'Thesis'; navigate(true);", context);
  assert.equal(relocks, 1, 'reloading the open protected chat keeps it unlocked');
  vm.runInContext('navigate();', context);
  assert.equal(relocks, 2, 'leaving a chat with protected notes must relock its project');
  vm.runInContext('navigate();', context);
  assert.equal(relocks, 2, 'only once');
  console.log('Navigation cancellation, Notes relock and protected chat relock checks passed.');
})();
