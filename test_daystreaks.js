// Run: node test_daystreaks.js.
const fs=require('node:fs'),vm=require('node:vm');
const html=fs.readFileSync(__dirname+'/index.html','utf8');
const calHelpers=html.slice(html.indexOf('const calDate ='),html.indexOf('let calFocus ='));
const counter=html.slice(html.indexOf('const daystreakDays='),html.indexOf('function renderDaystreaks'));
vm.runInNewContext(calHelpers+counter+`
const assert=require('node:assert/strict');
assert.equal(daystreakDays('2026-10-25','2026-10-25'),0);
assert.equal(daystreakDays('2026-10-24','2026-10-25'),1);
assert.equal(daystreakDays('2024-02-28','2024-03-01'),2);
assert.equal(daystreakDays('2025-12-31','2026-01-01'),1);
assert.equal(daystreakDays('2026-03-07','2026-03-09'),2);
assert.equal(daystreakDays('2026-10-31','2026-11-02'),2);
assert.equal(daystreakDays('2026-10-26','2026-10-25'),0);
console.log('Daystreak elapsed-day, leap-year, and daylight-saving checks passed.');
`,{require,console,Intl,Date});
