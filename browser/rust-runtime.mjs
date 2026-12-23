// Both modules are built from src/lib.rs. Prefer WebAssembly. A second build
// translates the same Rust handler to static JavaScript for incompatible engines.
const integrity = '__WASM_INTEGRITY__';
const ledger = __LEDGER_FIXTURE__;

function assertResult(valid) {
  if (!valid) throw Error('WASM_RUNTIME');
}

function sameKey(a, b) {
  const parents = a.loc ?? [];
  return (
    a.kt === b.kt &&
    a.pk === b.pk &&
    parents.length === (b.loc?.length ?? 0) &&
    parents.every(({ kt, lk }, i) => kt === b.loc[i].kt && lk === b.loc[i].lk)
  );
}

// Check the output of a successful Rust selection against this five-Item
// fixture. It has exactly one statement and both entries name the same shop.
// Rust still owns query validation, work limits and the response itself.
function checkLedger(result, { query = ledger.query, directory = true, owner = true }) {
  const [account, statement, first, second, merchant] = ledger.items;
  const visible = (item) => (item.key.kt === 'merchant' ? directory : owner);
  const root = ledger.items.find((item) => sameKey(item.key, query.root) && visible(item));
  if (!root) return assertResult(result === null);
  const links = {
    statements: [statement],
    entries: [first, second],
    account: [account],
    statement: [statement],
    merchant: [merchant],
  };
  function visit(node, item, { select, expand = {} }) {
    assertResult(sameKey(item.key, node.key));
    assertResult(Object.keys(node.fields).length === select.length);
    for (const field of select) assertResult(node.fields[field] === item[field]);
    assertResult(Object.keys(node.edges).length === Object.keys(expand).length);
    for (const [name, plan] of Object.entries(expand)) {
      const { where = {}, offset = 0, limit = 10 } = plan;
      const rows = links[name].filter(
        (row) => visible(row) && Object.entries(where).every(([k, v]) => row[k] === v)
      );
      const end = offset + limit;
      const expected = rows.slice(offset, end);
      const { nodes, nextOffset } = node.edges[name];
      assertResult(nextOffset === (end < rows.length ? end : null));
      assertResult(Array.isArray(nodes) && nodes.length === expected.length);
      expected.forEach((row, i) => visit(nodes[i], row, plan));
    }
  }
  visit(result, root, query);
}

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
    assertResult(team.items.length === 27);
    const request = { task: 'ledger', directory };
    checkLedger(JSON.parse(execute(JSON.stringify(request))), request);
  }
  return { execute, engine };
}

async function wasm(signal) {
  if (typeof WebAssembly === 'undefined' || typeof WebAssembly.instantiate !== 'function')
    throw Error('WASM_UNAVAILABLE');
  // WebKit 16.4 and 17.x could pass a cold probe and later stall, truncate a
  // result or reject a valid request. Check desktop Safari and iOS WebViews
  // before loading the binary. WebKit 18+ takes the normal path.
  const ua = navigator.userAgent;
  if (/AppleWebKit\//.test(ua) && /(?:Version\/|OS )(?:16|17)(?:[._\s]|$)/.test(ua))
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
  if (request.task === 'ledger') checkLedger(result, request);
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
