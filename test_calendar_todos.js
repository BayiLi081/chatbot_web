// Run: node test_calendar_todos.js. Calendar task markers use the saved task data directly.
const fs=require('node:fs'),vm=require('node:vm');
const html=fs.readFileSync(__dirname+'/index.html','utf8');
const helpers=html.slice(html.indexOf('const calDate ='),html.indexOf('let calFocus ='));
vm.runInNewContext(helpers+`
const assert=require('node:assert/strict');
const task={id:'task-1',title:'Finish report',notes:'Draft charts',project:'Research',area:'Work',tags:['writing'],when:'2026-10-25',deadline:'2026-10-30',completed:false,trashed:false};
const events=calTodoEvents([task]);
assert.equal(events.length,2);
assert.equal(events[0].kind,'todo');
assert.equal(events[0].color,'yellow');
assert.equal(events[0].title,'To-do: Finish report');
assert.equal(events[0].start,'2026-10-25');
assert.equal(events[0].end,'2026-10-26');
assert.equal(events[1].kind,'deadline');
assert.equal(events[1].color,'red');
assert.equal(events[1].start,'2026-10-30');
assert.equal(events[1].end,'2026-10-31');
assert.ok(events.every(e=>e.allDay&&e.task===task));
assert.ok(events[0].description.includes('writing'));
assert.equal(task.title,'Finish report');
assert.equal(calTodoEvents([{...task,when:''}]).length,1);
assert.equal(calTodoEvents([{...task,when:'',deadline:''}]).length,0);
assert.equal(calTodoEvents([{...task,completed:true}]).length,0);
assert.equal(calTodoEvents([{...task,trashed:true}]).length,0);
const sameDay=calTodoEvents([{...task,deadline:task.when}]);
assert.equal(sameDay.length,2);assert.notEqual(sameDay[0].id,sameDay[1].id);
// End dates remain exclusive across year boundaries and daylight-saving changes.
for(const [day,next] of [['2026-12-31','2027-01-01'],['2026-03-08','2026-03-09'],['2026-11-01','2026-11-02']]){
  assert.equal(calTodoEvents([{...task,when:day,deadline:''}])[0].end,next);
}
const edited=calTodoEvents([{...task,when:'2026-11-10',title:'Updated report'}]);
assert.equal(edited[0].start,'2026-11-10');assert.equal(edited[0].title,'To-do: Updated report');
// a project's calendar shows its saved events and its to-dos' dates; '' (All calendars) shows everything
const seminar={title:'Seminar',project:'PhD!'};
assert.ok(calInProject(seminar,'')&&calInProject(seminar,'PhD!')&&!calInProject(seminar,'Research'));
assert.ok(events.every(e=>calInProject(e,'Research')&&!calInProject(e,'PhD!')));
assert.ok(calInProject({title:'Old event'},'')&&!calInProject({title:'Old event'},'PhD!'));  // saved before projects
console.log('Calendar task dates, deadline colors, editing, completion, date boundary and project calendar checks passed.');
`,{require,console,Intl,Date});
