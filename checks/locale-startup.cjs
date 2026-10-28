const assert = require('node:assert/strict');
const fs = require('node:fs');
const vm = require('node:vm');
const read = name => fs.readFileSync(`dist/${name}`, 'utf8');
function page(language, blockedStorage = false, theme = null, systemDark = false) {
  const callbacks = {}, buttons = {};
  for (const id of ['#language-toggle', '#theme-toggle']) buttons[id] = {
    attributes: {}, addEventListener() {},
    setAttribute(k,v) {this.attributes[k]=v;},
    getAttribute(k) {return this.attributes[k];}
  };
  const nodes = ['Help us build Edurima','0 / 9 blocks'].map(nodeValue => ({nodeValue,parentElement:{closest:()=>false}}));
  const root = {lang:'en',dir:'ltr',dataset:{}};
  const document = {
    documentElement:root, body:{}, title:'',
    addEventListener(name,fn) {callbacks[name]=fn;}, dispatchEvent() {},
    querySelector: id=>buttons[id], querySelectorAll:()=>[],
    createTreeWalker() {let i=-1;return {nextNode(){return ++i<nodes.length;},get currentNode(){return nodes[i];}};}
  };
  const context = vm.createContext({document,NodeFilter:{SHOW_TEXT:4},Event:class {},
    matchMedia:()=>({matches:systemDark}),localStorage:{getItem(key){if(blockedStorage)throw Error('disabled');return key==='edurima-language'?language:key==='edurima-theme'?theme:null;},setItem(){}}
  });
  context.window=context;
  const run = name=>vm.runInContext(read(name),context);
  return {run,root,nodes,callbacks};
}
// A saved Arabic choice prevents English content from being shown during startup.
const ar=page('ar');ar.run('preferences-init.js');
assert.equal(ar.root.lang,'ar');assert.equal(ar.root.dir,'rtl');
assert.ok('localePending' in ar.root.dataset);
ar.run('translations.js');ar.run('locale.js');
assert.equal(ar.nodes[0].nodeValue,'ساعدنا في بناء إديوريما');
assert.equal(ar.nodes[1].nodeValue,'0 / 9 وحدات');
assert.ok(!('localePending' in ar.root.dataset));
ar.callbacks.DOMContentLoaded();assert.equal(ar.root.lang,'ar');
// First-time English visitors do not wait behind the Arabic startup guard.
const en=page(null);en.run('preferences-init.js');assert.ok(!('localePending' in en.root.dataset));
en.run('translations.js');en.run('locale.js');assert.equal(en.nodes[0].nodeValue,'Help us build Edurima');
// A failed locale download and unavailable storage both leave readable content.
const failed=page('ar');failed.run('preferences-init.js');failed.callbacks.DOMContentLoaded();
assert.equal(failed.root.lang,'en');assert.equal(failed.root.dir,'ltr');assert.ok(!('localePending' in failed.root.dataset));
const blocked=page('ar',true);blocked.run('preferences-init.js');assert.equal(blocked.root.lang,'en');assert.ok(!('localePending' in blocked.root.dataset));
console.log('Locale startup checks passed: saved Arabic, English, failed assets, and blocked storage.');

// Default stays light/English on a dark operating system; explicit choices persist.
const firstVisit=page(null,false,null,true);firstVisit.run('preferences-init.js');
assert.equal(firstVisit.root.dataset.theme,'light');assert.equal(firstVisit.root.lang,'en');
const saved=page('ar',false,'dark',false);saved.run('preferences-init.js');
assert.equal(saved.root.dataset.theme,'dark');assert.equal(saved.root.lang,'ar');
console.log('Defaults checked: light/English regardless of system theme; saved choices preserved.');
