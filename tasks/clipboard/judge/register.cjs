const fs = require('node:fs');
const path = require('node:path');
const Module = require('node:module');
const ts = require('typescript');
const resolve = Module._resolveFilename;
Module._resolveFilename = function (request, ...rest) {
  if (request === '@wrenlore/editor-ext') return path.resolve('packages/editor-ext/src/lib/utils.ts');
  return resolve.call(this, request, ...rest);
};
require.extensions['.ts'] = (mod, name) => {
  const {outputText, diagnostics} = ts.transpileModule(fs.readFileSync(name,'utf8'), {
    fileName: name, compilerOptions: {module: ts.ModuleKind.CommonJS, target: ts.ScriptTarget.ES2022}, reportDiagnostics: true});
  if (diagnostics.some(d => d.category === ts.DiagnosticCategory.Error)) throw Error('TypeScript syntax error in '+name);
  mod._compile(outputText,name);
};
