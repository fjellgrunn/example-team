// A worker handles exactly one runtime. Only data crosses the boundary.
// None of the strings in a request are evaluated as source code.
const language = new URL(self.location.href).searchParams.get('runtime');

async function boot() {
  if (language === 'typescript') {
    const ts = await import('./typescript.mjs');
    return ts.execute;
  }
  if (language === 'rust') {
    const { runRust } = await import('./rust-runtime.mjs');
    return runRust;
  }
  if (language === 'python') {
    const index = new URL('./pyodide/', import.meta.url);
    const { loadPyodide } = await import(new URL('pyodide.mjs', index).href);
    const py = await loadPyodide({
      indexURL: index.href,
      packageBaseUrl: index.href,
      fullStdLib: false,
      jsglobals: Object.create(null),
    });
    const res = await fetch(new URL('./examples.zip', import.meta.url));
    if (!res.ok) throw Error('Python examples unavailable');
    py.unpackArchive(await res.arrayBuffer(), 'zip', { extractDir: '/cup' });
    py.runPython(`
import json, sys
sys.path.insert(0, "/cup/python")
from team import run
def run_example(data):
    request = json.loads(data)
    if request.get("task") == "roundtrip":
        from bridge import inspect_roundtrip
        from fjell_types import Item
        items = request["items"]
        if len(items) > 64:
            raise ValueError("Cup too large")
        return json.dumps(inspect_roundtrip([Item(row) for row in items]),allow_nan=False)
    return json.dumps(run(request), allow_nan=False)
`);
    const handle = py.globals.get('run_example');
    return (request) => JSON.parse(handle(JSON.stringify(request)));
  }
  throw Error('Unknown language');
}

let ready;
self.onmessage = async ({ data: { id, request } }) => {
  let execute;
  try {
    ready ??= boot();
    execute = await ready;
  } catch {
    self.postMessage({ id, error: 'UNAVAILABLE' });
    return;
  }
  try {
    const output = await execute(request);
    if (language === 'rust') self.postMessage({ id, language, ...output });
    else self.postMessage({ id, language, result: output });
  } catch (failure) {
    if (language === 'rust') {
      const safe = [
        'BUDGET',
        'INVALID_QUERY',
        'WASM_UNAVAILABLE',
        'WASM_DOWNLOAD',
        'WASM_START',
        'WASM_RUNTIME',
        'WASM_TIMEOUT',
      ];
      self.postMessage({
        id,
        error: safe.includes(failure?.message) ? failure.message : 'WASM_RUNTIME',
      });
      return;
    }
    const error =
      failure.code === 'BUDGET' || /budget|work limit/i.test(String(failure))
        ? 'BUDGET'
        : 'INVALID_QUERY';
    self.postMessage({ id, error });
  }
};
