const test = require('node:test');
const assert = require('node:assert/strict');
const { JSDOM } = require('jsdom');
const win = new JSDOM('<body></body>').window;
for (const key of ['window','document','navigator']) Object.defineProperty(globalThis,key,{configurable:true,value:win[key]});
const {execCommandCopy} = require('../packages/editor-ext/src/lib/utils.ts');
test('successful fallback copies the supplied text and cleans up',() => {
  let selected;
  document.execCommand = cmd => { assert.equal(cmd,'copy'); selected=document.querySelector('textarea').value; return true; };
  execCommandCopy('hello WrenLore');
  assert.equal(selected,'hello WrenLore');
  assert.equal(document.querySelector('textarea'),null);
});
