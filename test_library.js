// Run: node test_library.js. Composable filters, hierarchy traversal and literal search.
const fs = require('node:fs'), vm = require('node:vm'), assert = require('node:assert/strict');
const html = fs.readFileSync(__dirname + '/index.html','utf8');
const source = html.slice(html.indexOf('const libraryUI ='),html.indexOf('async function showLibrary()'));
const ctx = {};
vm.runInNewContext(source,ctx);
const collections = [{id:'a',name:'Research',parent:null},{id:'b',name:'Methods',parent:'a'},{id:'c',name:'Teaching',parent:null}];
const item = (id, kind, cs, tags, year, starred=false) => ({id,kind,name:id,title:'Source',metadata:{collections:cs,tags,year,starred,notes:id==='Beta'?'station access':'',author:'Lee'}});
const data = {collections,items:[item('Alpha','papers',['a','c'],['GPS','review'],'2024',true),item('Beta','files',['b'],['GPS'],'2026'),item('Gamma','images',[],[],'')]};
const state = {scope:'all',query:'',kind:'',tags:[],sort:'name',recursive:false};
const ids = override => Array.from(ctx.libraryFilter(data,{...state,...override}),i=>i.id);
assert.deepEqual(ids({scope:'a'}),['Alpha']);
assert.deepEqual(ids({scope:'a',recursive:true}),['Alpha','Beta']);
assert.deepEqual(ids({scope:'a',recursive:true,tags:['GPS'],kind:'files',query:'station'}),['Beta']);
assert.deepEqual(ids({tags:['GPS','review']}),['Alpha']);
assert.deepEqual(ids({scope:'unfiled'}),['Gamma']);
assert.deepEqual(ids({scope:'starred'}),['Alpha']);
assert.deepEqual(ids({sort:'year'}),['Beta','Alpha','Gamma']);
assert.deepEqual(ids({query:'LEE'}),['Alpha','Beta','Gamma']);
assert.deepEqual(ids({query:'<img onerror=alert(1)>'}),[]);
assert.equal(ctx.libraryCollectionPath(collections,'b'),'Research / Methods');
assert.deepEqual(Array.from(ctx.libraryDescendants(collections,'a')),['a','b']);
// Defensive traversal terminates even if imported state contains a cycle.
assert.equal(ctx.libraryDescendants([{id:'a',parent:'b'},{id:'b',parent:'a'}],'a').size,2);
console.log('Library filtering, combined tags, nested collections, sorting and literal search passed.');

// Import picker includes direct PDFs, excludes chats/images/current-project papers, and composes collections/search.
const importData = {collections, items:[
  {...item('Direct','pdfs',['b'],[],'2026'),file:'direct',metadata:{collections:['b'],author:'Ada',label:'Uploaded paper'}},
  {...item('Other','papers',['a'],[],'2024'),project:'other'},
  {...item('Here','papers',['a'],[],'2025'),project:'current'},
  item('Chat','files',['b'],[],'2026'), item('Image','images',['b'],[],''),
  {...item('Unfiled','pdfs',[],[],''),file:'unfiled'}
]};
const imports = (scope='all',query='') => Array.from(ctx.libraryImportCandidates(importData,'current',scope,query),i=>i.id);
assert.deepEqual(imports(),['Other','Unfiled','Direct']);
assert.deepEqual(imports('a'),['Other','Direct']);
assert.deepEqual(imports('b','ada'),['Direct']);
assert.deepEqual(imports('unfiled'),['Unfiled']);
assert.deepEqual(imports('c'),[]);
assert.deepEqual(imports('a','<img>'),[]);
console.log('Library import picker direct PDFs, collection descendants, search and source exclusions passed.');
