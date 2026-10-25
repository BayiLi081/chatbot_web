// Run: node test_todo_views.js.
const fs=require('node:fs'), vm=require('node:vm');
const html=fs.readFileSync(__dirname+'/index.html','utf8');
const helpers=html.slice(html.indexOf('const TODO_LISTS'),html.indexOf('async function todoRequest'));
vm.runInNewContext(helpers+`
const assert=require('node:assert/strict');
const day='2026-10-25';
const base={status:'inbox',when:'',deadline:'',completed:false,trashed:false,project:'Research'};
const matches=(patch,view)=>todoMatches({...base,...patch},view,day,'Research');
assert.ok(matches({},'inbox'));
assert.ok(!matches({},'today'));
assert.ok(matches({status:'scheduled',when:'2026-10-24'},'today'));
assert.ok(matches({status:'someday',deadline:day},'today'));
assert.ok(matches({status:'scheduled',when:'2026-10-26'},'upcoming'));
assert.ok(!matches({status:'scheduled',when:day},'upcoming'));
assert.ok(matches({status:'anytime'},'anytime'));
assert.ok(matches({status:'someday'},'someday'));
assert.ok(matches({completed:true},'logbook'));
assert.ok(!matches({completed:true},'project'));
assert.ok(matches({},'project'));
assert.ok(matches({trashed:true},'trash'));
for(const view of ['inbox','today','upcoming','anytime','someday','project','logbook'])assert.ok(!matches({trashed:true},view));
console.log('To-do list filtering and overdue-date checks passed.');
`,{require, console, calDate:()=> '2026-10-25'});
