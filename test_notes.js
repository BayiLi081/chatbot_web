// Run: node test_notes.js. Ask project / section / page must attach that scope's notes and nothing else;
// Export must write a page with front matter that reads back as the page's own details.
const fs=require('node:fs'), vm=require('node:vm'), assert=require('node:assert/strict');
const html=fs.readFileSync(__dirname+'/index.html','utf8');
const helpers=html.slice(html.indexOf('// Notes: OneNote-style'),html.indexOf('const notesStatus'));
const {notesInScope,notesExport,noteMarkdown,noteFileName,noteFileURL,noteFileCitation,noteRecName}=vm.runInNewContext(helpers+';({notesInScope,notesExport,noteMarkdown,noteFileName,noteFileURL,noteFileCitation,noteRecName})');

const page=(key,project,section,createdAt)=>({id:'ID-'+key,title:'Title '+key,body:'BODY-'+key,project,section,createdAt,updatedAt:createdAt});
const all=[page('m2','Thesis','Methods',3),page('r1','Thesis','Results',2),page('m1','Thesis','Methods',1),page('t0','Thesis','',4),
  page('o1','Elsewhere','Methods',5),page('d1','','',6)];
const ids=scope=>notesInScope(all,scope).map(n=>n.id.slice(3));
assert.deepEqual(ids({project:'Thesis'}),['t0','m1','m2','r1']);  // reading order: by section, then oldest first
assert.deepEqual(ids({project:'Thesis',section:'Methods'}),['m1','m2']);  // not Elsewhere's Methods section
assert.deepEqual(ids({pageId:'ID-d1'}),['d1']);  // a draft is asked on its own
assert.deepEqual(ids({project:''}),[]);  // drafts are never sent as a group
const text=notesExport('Thesis › Methods',notesInScope(all,{project:'Thesis',section:'Methods'}));
assert.ok(text.startsWith('# Notes: Thesis › Methods') && text.includes('2 pages'));
assert.ok(['BODY-m1','BODY-m2','Title m1','Thesis › Methods'].every(s=>text.includes(s)));
assert.ok(['BODY-r1','BODY-t0','BODY-o1','BODY-d1'].every(s=>!text.includes(s)), 'notes outside the scope leaked');
assert.ok(!text.includes('ID-'), 'no internal ids');
console.log('Notes Ask scoping checks passed.');

// Export: YAML front matter (values are JSON strings, which YAML reads the same), then the title and the page
const filed={id:'ID-x',title:'Radius: "200 m"?',body:'## Why\n- a\n\n',project:'Thesis',section:'Methods',createdAt:0,updatedAt:86400};
const md=noteMarkdown(filed,new Date(Date.UTC(2026,9,25)));
const [before,head,rest]=md.split(/^---$/m);
assert.equal(before,'');
const meta=Object.fromEntries(head.trim().split('\n').map(line=>[line.slice(0,line.indexOf(':')),line.slice(line.indexOf(':')+2)]));
assert.deepEqual(Object.keys(meta),['title','project','section','location','created','updated','exported','source']);
assert.deepEqual([meta.title,meta.project,meta.section,meta.location].map(v=>JSON.parse(v)),['Radius: "200 m"?','Thesis','Methods','Thesis › Methods']);
assert.deepEqual([meta.created,meta.updated,meta.exported,meta.source],
  ['1970-01-01T00:00:00.000Z','1970-01-02T00:00:00.000Z','2026-10-25T00:00:00.000Z','PAI Notes']);
assert.equal(rest,'\n\n# Radius: "200 m"?\n\n## Why\n- a\n');
const draft=noteMarkdown({...filed,title:'',project:'',section:''});
assert.ok(!/^(project|section):/m.test(draft) && draft.includes('location: "To be classified"') && draft.includes('title: "Untitled page"'));
assert.ok(!draft.includes('ID-'), 'no internal ids');
assert.equal(noteFileName(filed),'Radius 200 m.md');
assert.equal(noteFileName({title:'a/b\\c. '}),'a b c.md');
assert.equal(noteFileName({title:'...'}),'Untitled page.md');
assert.equal(noteFileName({title:'x'.repeat(150)}).length,103);
console.log('Notes Markdown export checks passed.');

// Voice recordings: YYYYMMDD-HHMMSS-Project-NN.mp3, NN counting on per project and day, names safe as file names
const at=new Date(2026,10,5,9,3,7), rec=(project,name)=>({project,name});
assert.equal(noteRecName('Thesis',at,[]),'20261105-090307-Thesis-01.mp3');
assert.equal(noteRecName('Thesis',at,[rec('Thesis','20261105-080000-Thesis-01.mp3'),rec('Thesis','20261105-081500-Thesis-03.mp3'),
  rec('Thesis','20261104-120000-Thesis-07.mp3'),rec('Other','20261105-080000-Other-09.mp3'),rec('Thesis','20261105-notes.pdf')]),
  '20261105-090307-Thesis-04.mp3');  // after 03: not yesterday's 07, another project's 09 or a non-recording
assert.equal(noteRecName('A/B: "c"',at,[]),'20261105-090307-A B c-01.mp3');
console.log('Notes voice recording name checks passed.');

// Relocking forgets credentials and protected content immediately, then revokes on the server after saves.
(async () => {
  let finishSave, cleared = 0;
  const requests = [], save = new Promise(resolve => { finishSave = resolve; });
  const src = html.slice(html.indexOf('let notesKeys ='), html.indexOf('async function notesReload'));
  const ctx = {JSON_HEADERS: {'X-CSRFToken': 'csrf'}, notesFlush: () => save,
    document: {querySelector: () => ({replaceChildren: () => { cleared++; }})},
    fetch: async (url, opts) => { requests.push({url, opts}); return {ok: true}; }};
  vm.createContext(ctx);
  vm.runInContext("let notesFiles = [{project:'Private',name:'secret.pdf'}, {project:'Open',name:'public.pdf'}]; let notesAll = [{project:'Private', body:'SECRET'}, {project:'Open', body:'public'}];" + src + ";notesKeys={Private:'key'}; notesLocks={Private:1};", ctx);
  vm.runInContext('let previewClosed = 0; notesFilePreview = () => { previewClosed++; };', ctx);
  const pending = vm.runInContext('notesRelock()', ctx);
  assert.equal(vm.runInContext('previewClosed', ctx), 1, 'relocking must close the PDF preview');
  assert.equal(vm.runInContext('Object.keys(notesKeys).length', ctx), 0);
  assert.equal(vm.runInContext("notesAll.some(n => n.body === 'SECRET')", ctx), false);
  assert.equal(vm.runInContext('notesAll.length', ctx), 1);
  assert.equal(vm.runInContext('notesFiles.length', ctx), 1);
  assert.equal(vm.runInContext('notesFiles[0].name', ctx), 'public.pdf');
  assert.equal(cleared, 1);
  assert.equal(requests.length, 0, 'save must finish before revocation');
  finishSave(); await pending;
  assert.equal(requests[0].url, '/api/notes/unlock');
  assert.equal(requests[0].opts.headers['X-Notes-Keys'], 'key');
  assert.equal(requests[0].opts.keepalive, true);
  assert.ok(html.includes("addEventListener('pagehide', () => { notesRelock(); })"));
  console.log('Notes credential clearing, content clearing and server revocation checks passed.');
})().catch(e => { console.error(e); process.exitCode = 1; });

// Citations survive saving/reopening, escape Markdown labels and project names, and contain no credentials.
const file = {id:'12345678-1234-1234-1234-123456789abc', name:'Report [draft]*.pdf', project:'Lab (A) #2 / 中文'};
const cite = noteFileCitation(file), fileURL = noteFileURL(file);
assert.ok(cite.startsWith('[Report \\[draft\\]\\*.pdf]('));
assert.equal(new URL(fileURL, 'http://localhost').searchParams.get('project'), file.project);
assert.ok(!fileURL.includes('(') && !fileURL.includes(')'));
assert.ok(!cite.includes('key'));
assert.equal(cite, noteFileCitation(JSON.parse(JSON.stringify(file))));
console.log('Notes stable file citation and Markdown escaping checks passed.');

// Transcribe: audio is decoded and transcribed in the page. The server sees only the file download and the new page,
// which holds a citation of the audio and the text, in the audio's project.
(async () => {
  const src = helpers + html.slice(html.indexOf('// Voice recording: encoded'), html.indexOf('async function showNotes'));
  const requests = [], calls = [];
  const ctx = {JSON_HEADERS: {}, errorOf: async () => 'failed', addEventListener() {}, notesFlush() {}, renderNotes() {},
    document: {querySelector: () => null}, showPrompt: async () => ' Chinese ',
    OfflineAudioContext: class { constructor(...a) { assert.deepEqual(a, [1, 1, 16000]); } async decodeAudioData() { return {getChannelData: () => new Float32Array(16000 * 70)}; } },
    asr: async (audio, opts) => { calls.push([audio.length, opts.language]); return {text: ` part ${calls.length} `}; },
    fetch: async (url, opts = {}) => { requests.push({url, method: opts.method || 'GET', body: opts.body});
      return {ok: true, arrayBuffer: async () => new ArrayBuffer(8), json: async () => ({id: 'P1', ...JSON.parse(opts.body)})}; }};
  vm.createContext(ctx);
  vm.runInContext(src + ';notesAsr = Promise.resolve(asr);', ctx);
  const audio = {id: '11111111-1111-1111-1111-111111111111', project: 'Thesis', name: '20261115-093000-Thesis-01.mp3', size: 8};
  ctx.audio = audio;
  await vm.runInContext('notesTranscribe(audio)', ctx);
  assert.match(vm.runInContext('notesRecMsg', ctx), /^Saved the transcript/);
  assert.deepEqual(calls, [[480000, 'chinese'], [480000, 'chinese'], [160000, 'chinese']]);  // 70 s in 30 s windows
  const url = noteFileURL(audio);
  assert.deepEqual(requests.map(r => r.method + ' ' + r.url), ['GET ' + url, 'POST /api/notes']);
  assert.deepEqual(JSON.parse(requests[1].body), {project: 'Thesis', title: 'Transcript 20261115-093000-Thesis-01',
    body: `[20261115-093000-Thesis-01.mp3](${url})\n\npart 1\n\npart 2\n\npart 3`});
  assert.equal(vm.runInContext("notesAll.at(-1).id + notesTranscribing", ctx), 'P1');
  console.log('Notes transcription checks passed: local model only, file download and new page only.');
})().catch(e => { console.error(e); process.exitCode = 1; });
