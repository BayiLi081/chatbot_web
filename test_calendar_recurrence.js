// Run: node test_calendar_recurrence.js (no server required).
const fs = require('node:fs');
const vm = require('node:vm');
const source = fs.readFileSync(__dirname + '/index.html', 'utf8');
const helpers = source.slice(source.indexOf('const calDate ='), source.indexOf('let calFocus ='));
vm.runInNewContext(helpers + `
const assert = require('node:assert/strict');
const date = s => new Date(s+'T12:00');
const event = (start, end, frequency, calendar='gregorian', until='') => ({start,end,allDay:true,recurrence:{frequency,calendar,until}});
const dates = (e,a,b) => calOccurrences(e,date(a),date(b)).map(o=>o.start);
assert.deepEqual(dates(event('2026-01-31','2026-02-01','monthly'),'2026-02-01','2026-04-01'), ['2026-03-31']);
assert.deepEqual(dates(event('2024-02-29','2024-03-01','yearly'),'2025-01-01','2029-01-01'), ['2028-02-29']);
assert.deepEqual(dates(event('2026-03-01','2026-03-02','weekly','gregorian','2026-03-15'),'2026-03-01','2026-04-01'), ['2026-03-01','2026-03-08','2026-03-15']);
assert.deepEqual(dates(event('2025-01-29','2025-01-30','yearly','chinese'),'2026-01-01','2027-01-01'), ['2026-02-17']);
assert.equal(calLunarDate(date('2026-02-17')),'正月初一');
assert.deepEqual(dates(event('2025-07-25','2025-07-26','yearly','chinese'),'2026-01-01','2027-01-01'), []);
const monthly=dates(event('2026-02-17','2026-02-18','monthly','chinese'),'2026-02-17','2026-06-01');
assert.ok(monthly.length>=4);
monthly.forEach(s=>assert.equal(calLunarParts(date(s)).day,1));
// Include occurrences beginning before the visible window when they span into it.
const spanning=calOccurrences(event('2026-01-01T22:00','2026-01-03T01:00','weekly'),date('2026-01-09'),date('2026-01-10'));
assert.ok(spanning.some(e=>e.start==='2026-01-08T22:00'&&e.end==='2026-01-10T01:00'));
assert.deepEqual(dates(event('2026-01-05','2026-01-06','daily'),'2026-01-01','2026-01-07'), ['2026-01-05','2026-01-06']);
// Fill with AI: the model names a lunar date, the page finds its Gregorian date; leap months are skipped
assert.equal(calDate(calFromLunar(9,15,date('2026-01-01'))),'2026-10-24');
const notLeap=calFromLunar(6,17,date('2025-07-20'));  // 2025-08-10 is 閏六月十七
assert.ok(calDate(notLeap)>'2025-08-10' && calLunarParts(notLeap).month==='六月', calDate(notLeap));
assert.equal(calLunarParts(calFromLunar(0,1,date('2026-03-01'))).day,1);
// the form's 農曆 month/day pickers read and show the start date's lunar date
assert.deepEqual(calLunarNumber(date('2025-08-10')),{month:6,day:17,leap:true});
assert.equal(calLunarMonths[calLunarNumber(date('2026-12-20')).month-1]+calLunarDayName(calLunarNumber(date('2026-12-20')).day),calLunarDate(date('2026-12-20')));
assert.deepEqual([1,10,15,20,21,30].map(calLunarDayName),['初一','初十','十五','二十','廿一','三十']);
// reference dates from the Hong Kong Observatory's official conversion tables (hko.gov.hk/en/gts/time/conversion.htm):
// new years, festivals, leap months (2033's is the eleventh), and every month that browsers' ICU 78 gets a day wrong
for (const [day, lunar] of [
  ['1901-02-19', '正月初一'], ['1978-09-03', '八月初一'], ['1999-01-17', '臘月初一'], ['2012-08-17', '七月初一'],
  ['2018-11-07', '九月三十'], ['2023-03-22', '閏二月初一'], ['2025-01-29', '正月初一'], ['2025-07-25', '閏六月初一'],
  ['2025-10-06', '八月十五'], ['2026-02-17', '正月初一'], ['2026-09-25', '八月十五'], ['2027-02-05', '臘月廿九'],
  ['2027-02-06', '正月初一'], ['2030-02-02', '臘月三十'], ['2030-02-03', '正月初一'], ['2033-12-22', '閏冬月初一'],
  ['2057-09-28', '九月初一'], ['2070-03-12', '二月初一'], ['2100-02-08', '臘月三十'],
]) assert.equal(calLunarDate(date(day)), lunar, day);
// outside the table's years there is no lunar date, and a lunar series shows only its first occurrence
assert.equal(calLunarDate(date('1901-02-18')), '');
assert.equal(calLunarNumber(date('2100-02-09')), null);
assert.deepEqual(dates(event('1890-01-21','1890-01-22','yearly','chinese'),'1890-01-01','1892-01-01'), ['1890-01-21']);
// a yearly 正月初一 lands on the official new year, not ICU's day-late 2027-02-07
assert.deepEqual(dates(event('2026-02-17','2026-02-18','yearly','chinese'),'2026-03-01','2031-01-01'),
  ['2027-02-06','2028-01-26','2029-02-13','2030-02-03']);
console.log('Gregorian and lunar recurrence checks passed.');
`, {require, console, Date});  // no Intl: lunar dates must come from the table, never the browser's own calendar
