// Both modules are built from src/lib.rs. Prefer WebAssembly. A second build
// translates the same Rust handler to static JavaScript for incompatible engines.
const integrity = '__WASM_INTEGRITY__';

function checkMatch(result, directory) {
  // Transfers cannot rewrite this match. Refuse partial graphs and fail closed
  // if an engine returns a player on a restricted query.
  const players = ['p7', 'p8', 'p9', 'p11', 'p12', 'p13'];
  const rows = result.match.edges.appearances.nodes;
  if (rows.length !== players.length) throw Error('WASM_RUNTIME');
  for (const [index, row] of rows.entries()) {
    const signing = row.edges.registration.nodes[0];
    const names = signing.edges.player.nodes;
    if (
      row.key.pk !== index ||
      names.length !== (directory ? 1 : 0) ||
      (directory && names[0].key.pk !== players[index])
    )
      throw Error('WASM_RUNTIME');
  }
}

function verified(execute, engine) {
  // Older WebKit builds can start successfully, then trap or return incomplete
  // data after repeated calls. Exercise both graphs before accepting the engine.
  for (const directory of [true, false]) {
    const team = JSON.parse(execute(JSON.stringify({ task: 'team', directory })));
    checkMatch(team, directory);
    const ledger = JSON.parse(execute(JSON.stringify({ task: 'ledger', directory })));
    const entries = ledger.edges.statements.nodes[0].edges.entries.nodes;
    if (
      team.items.length !== 27 ||
      entries.length !== 2 ||
      entries[0].fields.amountMinor !== -1250 ||
      entries[1].fields.amountMinor !== -2300 ||
      entries.some((row) => row.edges.merchant.nodes.length !== (directory ? 1 : 0))
    )
      throw Error('WASM_RUNTIME');
  }
  return { execute, engine };
}

async function wasm(signal) {
  if (typeof WebAssembly === 'undefined' || typeof WebAssembly.instantiate !== 'function')
    throw Error('WASM_UNAVAILABLE');
  // Two WebKit 16.4 builds returned *different* answers after warm-up and
  // sometimes stalled, even after a passing cold check. Avoid starting Wasm
  // on that narrowly identified engine. WebKit 17+ takes the normal path.
  const ua = navigator.userAgent;
  if (/AppleWebKit\//.test(ua) && /(?:Version\/16\.4|OS 16_4)(?!\d)/.test(ua))
    throw Error('WASM_RUNTIME');
  let rust, bytes;
  try {
    // The small local binary also works on hosts without streaming compilation.
    [rust, bytes] = await Promise.all([
      import('./rust.js'),
      fetch(new URL('./rust_bg.wasm', import.meta.url), {
        signal,
        integrity,
        cache: 'force-cache', // build assets live under a content hash
        mode: 'same-origin',
        credentials: 'omit',
      }).then((response) => {
        if (!response.ok) throw Error('WASM_DOWNLOAD');
        return response.arrayBuffer();
      }),
    ]);
  } catch {
    throw Error('WASM_DOWNLOAD');
  }
  try {
    await rust.default({ module_or_path: bytes });
  } catch {
    throw Error('WASM_START');
  }
  return verified(rust.execute, 'wasm');
}

async function portable(reason) {
  try {
    const rust = await import('./rust-portable.mjs');
    return verified(rust.execute, 'rust-js');
  } catch {
    throw Error(reason);
  }
}

async function start() {
  const controller = new AbortController();
  let timer;
  const deadline = new Promise((_, reject) => {
    timer = setTimeout(() => reject(Error('WASM_TIMEOUT')), 15000);
  });
  try {
    return await Promise.race([wasm(controller.signal), deadline]);
  } catch (error) {
    return portable(error?.message?.startsWith('WASM_') ? error.message : 'WASM_RUNTIME');
  } finally {
    clearTimeout(timer);
    controller.abort();
  }
}

function evaluate({ execute, engine }, request) {
  let result;
  try {
    result = JSON.parse(execute(JSON.stringify(request)));
  } catch (error) {
    if (typeof error !== 'string' || error.startsWith('trap:')) throw Error('WASM_RUNTIME');
    // A valid selection can look invalid if the engine became unreliable
    // after startup. Check the fixed fixture before reporting a user error.
    if (engine === 'wasm') {
      try {
        verified(execute, engine);
      } catch {
        throw Error('WASM_RUNTIME');
      }
    }
    throw Error(/budget|work limit/i.test(error) ? 'BUDGET' : 'INVALID_QUERY');
  }
  if (request.task === 'team') checkMatch(result, request.directory !== false);
  return { result, engine };
}

// Share startup only. Each call rebuilds its own bounded fixture and policy.
let ready;
export async function runRust(request) {
  const current = (ready ??= start());
  let runtime;
  try {
    runtime = await current;
  } catch (error) {
    if (ready === current) ready = undefined;
    throw error;
  }
  try {
    return evaluate(runtime, request);
  } catch (error) {
    if (error.message === 'BUDGET' || error.message === 'INVALID_QUERY') throw error;
    if (runtime.engine !== 'wasm') throw Error('WASM_RUNTIME');
    if (ready === current) ready = portable('WASM_RUNTIME');
    return evaluate(await ready, request);
  }
}
