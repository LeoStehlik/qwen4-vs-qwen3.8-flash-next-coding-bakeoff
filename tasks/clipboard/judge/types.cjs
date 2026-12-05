const fs=require('node:fs'), ts=require('typescript');
const probe='/tmp/clipboard-contract.ts';
fs.writeFileSync(probe,`import { useClipboard, UseClipboardOptions, UseClipboardReturnValue } from '/work/apps/client/src/hooks/use-clipboard';
import { execCommandCopy, copyToClipboard } from '/work/packages/editor-ext/src/lib/utils';
const noCallback: UseClipboardOptions = {};
const opts: UseClipboardOptions = {timeout: 30, onError(error) { const message: string = error.message; }};
const hook: UseClipboardReturnValue = useClipboard(opts);
const copied: boolean = hook.copied;
const error: Error | null = hook.error;
const reset: void = hook.reset();
const run: void = hook.copy('sample');
const fallback: void = execCommandCopy('sample');
const editor: void = copyToClipboard('sample');`);
const options={noEmit:true,strict:true,esModuleInterop:true,skipLibCheck:true,module:ts.ModuleKind.CommonJS,target:ts.ScriptTarget.ES2022,
moduleResolution:ts.ModuleResolutionKind.Node10,types:[],baseUrl:'/deps/node_modules',paths:{'react':['@types/react/index.d.ts'],'@wrenlore/editor-ext':['/work/packages/editor-ext/src/lib/utils.ts']}};
const all=ts.getPreEmitDiagnostics(ts.createProgram([probe],options));
for(const d of all) console.log((d.file?.fileName??'compiler')+': '+ts.flattenDiagnosticMessageText(d.messageText,' '));
process.exitCode=all.length?1:0;
