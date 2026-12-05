const {test,beforeEach,afterEach} = require('node:test');
const assert = require('node:assert/strict');
const path = require('node:path');
const {JSDOM} = require('jsdom');
const win = new JSDOM('<body></body>',{url:'http://test.invalid:3000'}).window;
for(const key of ['window','document','navigator']) Object.defineProperty(globalThis,key,{configurable:true,value:win[key]});
globalThis.IS_REACT_ACT_ENVIRONMENT=true;
const React = require('react');
const {createRoot} = require('react-dom/client');
const {act} = React;
const {execCommandCopy,copyToClipboard} = require(path.resolve('packages/editor-ext/src/lib/utils.ts'));
const {useClipboard} = require(path.resolve('apps/client/src/hooks/use-clipboard.ts'));
let root, api;
const setClipboard = obj => Object.defineProperty(navigator,'clipboard',{value:obj,configurable:true});
const setFallback = fn => {document.execCommand=fn};
async function mount(options){
  const node=document.createElement('div');document.body.appendChild(node);
  root=createRoot(node);
  function Probe(){ api=useClipboard(options);return null; }
  await act(async()=>root.render(React.createElement(Probe)));
}
async function copy(text) { await act(async()=>{api.copy(text);await Promise.resolve()}) }
const tick=()=>new Promise(r=>setImmediate(r));
beforeEach(()=>{ delete navigator.clipboard; delete document.execCommand; document.body.replaceChildren(); root=null; });
afterEach(async()=>{if(root){await act(async()=>api.reset());await act(async()=>root.unmount())} document.body.replaceChildren()});
test('fallback copies the exact text and removes its temporary field',()=>{
  let selected;setFallback(cmd=>{assert.equal(cmd,'copy');selected=document.querySelector('textarea').value;return true});
  execCommandCopy('line 1\nnaïve 🪶');assert.equal(selected,'line 1\nnaïve 🪶');assert.equal(document.querySelector('textarea'),null);
});
test('fallback reports refusal and removes its temporary field',()=>{
  setFallback(()=>false);assert.throws(()=>execCommandCopy('refused'),Error);assert.equal(document.querySelector('textarea'),null);
});
test('fallback cleans up and reports an exception from the browser',()=>{
  setFallback(()=>{throw Error('clipboard locked')});assert.throws(()=>execCommandCopy('sensitive'),Error);assert.equal(document.querySelector('textarea'),null);
});
test('editor uses a successful modern clipboard write without a second copy',async()=>{
  let f=0,seen=[];setClipboard({writeText:async t=>{seen.push(t)}});setFallback(()=>{f++;return true});
  copyToClipboard('editor');await tick();assert.deepEqual(seen,['editor']);assert.equal(f,0);
});
test('editor can use a successful fallback when the asynchronous write rejects',async()=>{
  let f=0;setClipboard({writeText:async()=>{throw Error('denied')}});setFallback(()=>{f++;return true});
  copyToClipboard('editor');await tick();assert.equal(f,1);assert.equal(document.querySelector('textarea'),null);
});
test('editor remains best-effort when the fallback throws on plain HTTP',async()=>{
  let f=0;setFallback(()=>{f++;throw Error('unavailable')});assert.doesNotThrow(()=>copyToClipboard('editor'));
  await tick();assert.equal(f,1);assert.equal(document.querySelector('textarea'),null);
});
test('editor consumes the failure if both async and fallback writes fail',async()=>{
  let f=0;setClipboard({writeText:async()=>{throw Error('denied')}});setFallback(()=>{f++;throw Error('no fallback')});
  copyToClipboard('editor');await tick();await tick();assert.equal(f,1);assert.equal(document.querySelector('textarea'),null);
});
test('hook uses modern copy and reset clears success',async()=>{
  const texts=[],errors=[];let f=0;setClipboard({writeText:async t=>{texts.push(t)}});setFallback(()=>{f++;return true});
  await mount({timeout:30000,onError:e=>errors.push(e)});await copy('hook');assert.deepEqual(texts,['hook']);
  assert.equal(api.copied,true);assert.equal(api.error,null);assert.equal(f,0);assert.equal(errors.length,0);
  await act(async()=>api.reset());assert.equal(api.copied,false);assert.equal(api.error,null);
});
test('hook uses the fallback if the browser exposes no writeText function',async()=>{
  let f=0;setClipboard({});setFallback(()=>{f++;return true});
  await mount({timeout:30000});await copy('hook');assert.equal(f,1);assert.equal(api.copied,true);assert.equal(api.error,null);
});
test('denied modern write followed by a successful fallback counts as success',async()=>{
  let f=0;const errors=[];setClipboard({writeText:async()=>{throw Error('unavailable')}});setFallback(()=>{f++;return true});
  await mount({timeout:30000,onError:e=>errors.push(e)});await copy('hook');assert.equal(f,1);
  assert.equal(api.copied,true);assert.equal(api.error,null);assert.equal(errors.length,0);
});
test('final refusal clears stale copied state and emits one Error',async()=>{
  const errors=[];setFallback(()=>true);await mount({timeout:30000,onError:e=>errors.push(e)});
  await copy('first');assert.equal(api.copied,true);setFallback(()=>false);await copy('second');
  assert.equal(api.copied,false);assert.ok(api.error instanceof Error);assert.equal(errors.length,1);assert.ok(errors[0] instanceof Error);
});
test('a later successful copy clears an old error after both routes failed',async()=>{
  let f=0;const errors=[];setClipboard({writeText:async()=>{throw Error('denied')}});setFallback(()=>{f++;throw 'rejected'});
  await mount({timeout:30000,onError:e=>errors.push(e)});await copy('first');assert.ok(api.error instanceof Error);assert.equal(api.copied,false);
  assert.equal(errors.length,1);assert.ok(errors[0] instanceof Error);assert.equal(f,1);
  setClipboard({writeText:async()=>{}});await copy('retry');assert.equal(api.copied,true);assert.equal(api.error,null);assert.equal(errors.length,1);
});
test('a successful copy still clears the copied flag after its configured timeout',async()=>{
  setFallback(()=>true);await mount({timeout:30});await copy('temp');assert.equal(api.copied,true);
  await act(async()=>{await new Promise(r=>setTimeout(r,80))});assert.equal(api.copied,false);assert.equal(api.error,null);
});
