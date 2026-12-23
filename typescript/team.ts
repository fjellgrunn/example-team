import type { ComKey, PriKey } from '@fjell/types';
import {
  createGraph,
  identity,
  parent,
  type Key,
  type Row,
  type Source,
} from './vendor/graph-api/index.js';
import { id, record } from './vendor/graph-api/key.js';

// This module reads reviewed JSON fixtures, never a user-selected file or path.
// The CLI and browser supply the same files. Timestamps stay in portable JSON form.
type Document = Record<string, unknown>;
type Schema = Record<string, Omit<Source<void>, 'getMany' | 'children'>>;
export type Fixtures = {
  'team-items': Row[];
  'directory-items': Row[];
  'team-schema': Schema;
  'team-query': Document;
  'ledger-items': Row[];
  'ledger-schema': Schema;
  'ledger-query': Document;
  demo: Document;
};

export function index(rows: Row[]) {
  const table = new Map<string, Row>();
  for (const row of rows) {
    const token = identity(row.key);
    if (table.has(token)) throw Error('Duplicate');
    table.set(token, row);
  }
  return table;
}

// Stable, small, synthetic snapshots. Authorize before applying the page limit.
function readers(schema: Schema, rows: Row[], canRead: (key: Key) => boolean) {
  const table = index(rows);
  const sources: Record<string, Source<void>> = {};
  for (const [type, definition] of Object.entries(schema)) {
    sources[type] = {
      ...definition,
      async getMany(keys) {
        return keys.filter(canRead).flatMap((key) => table.get(identity(key)) ?? []);
      },
      async children(parents, { limit, offset, where }) {
        return parents.flatMap((owner) =>
          rows
            .filter((row) => {
              if (row.key.kt !== type || !canRead(row.key)) return false;
              const location = parent(row.key);
              return (
                location &&
                identity(location) === identity(owner) &&
                Object.entries(where).every(([k, v]) => row[k] === v)
              );
            })
            .slice(offset, offset + limit),
        );
      },
    };
  }
  return createGraph<void>({ sources, canRead });
}

// [example:key]
export function registration(
  team: string,
  number: number,
): ComKey<'registration', 'season', 'team'> {
  return {
    kt: 'registration',
    pk: number,
    loc: [
      { kt: 'season', lk: '2026' },
      { kt: 'team', lk: team },
    ],
  };
}
// [/example]

function sign(before: Row, key: Key, shirt: number, at: string): Row {
  return {
    key,
    refs: before.refs,
    shirt,
    position: before.position,
    start: at,
    end: null,
    events: { created: { at }, updated: { at }, deleted: { at: null } },
  };
}

function changeRoster(rows: Row[], change: unknown, revision: number) {
  const reject = (code: string) => ({ result: { code }, rows });
  if (!record(change) || Object.keys(change).length !== 4) return reject('invalid');
  const { player, to: team, shirt, revision: expected } = change;
  if (
    typeof player !== 'string' ||
    !id(player) ||
    (team !== 'harbor' && team !== 'summit') ||
    typeof shirt !== 'number' ||
    !Number.isInteger(shirt) ||
    shirt < 1 ||
    shirt > 99 ||
    typeof expected !== 'number' ||
    !Number.isInteger(expected) ||
    expected < 0 ||
    expected > 32
  ) {
    return reject('invalid');
  }
  if (expected !== revision) return reject('stale');
  const registrations = rows.filter((row) => row.key.kt === 'registration');
  const active = registrations.filter((row) => row.end === null);
  const current = active.filter(
    (row) =>
      row.refs?.player.key.kt === 'player' && row.refs.player.key.pk === player,
  );
  if (current.length !== 1) return reject('absent');
  const before = current[0];
  const season = identity({
    kt: 'season',
    pk: '2026',
    loc: [{ kt: 'team', lk: team }],
  });
  const destination = (row: Row) => {
    const owner = parent(row.key);
    return owner !== null && identity(owner) === season;
  };
  const sameTeam = destination(before);
  if (sameTeam && before.shirt === shirt) return reject('unchanged');
  if (active.some((row) => destination(row) && row.shirt === shirt))
    return reject('taken');

  const at = `2026-07-01T12:00:${String(revision).padStart(2, '0')}.000Z`;
  if (!record(before.events)) throw Error('Missing events');
  const events = { ...before.events, updated: { at } };
  const staged = index(rows);
  let target = before.key;
  if (sameTeam) {
    staged.set(identity(before.key), { ...before, shirt, events });
  } else {
    const number =
      1 +
      Math.max(...registrations.filter(destination).map((row) => Number(row.key.pk)));
    // [example:move]
    target = registration(team, number);
    if (staged.has(identity(target))) throw Error('Duplicate');
    staged.set(identity(before.key), { ...before, end: at, events });
    staged.set(identity(target), sign(before, target, shirt, at));
    // [/example]
  }
  return {
    result: {
      code: sameTeam ? 'renumbered' : 'transferred',
      from: before.key,
      to: target,
    },
    rows: [...staged.values()],
  };
}

function matchView(fixture: Fixtures, rows: Row[], directory: boolean) {
  // [example:match]
  const visible = (key: Key) => directory || key.kt !== 'player';
  const graph = readers(fixture['team-schema'], rows, visible);
  return graph.query(fixture['team-query']);
  // [/example]
}

async function team(fixture: Fixtures, request: Document, directory: boolean) {
  const changes = request.changes === undefined ? [] : request.changes;
  if (!Array.isArray(changes) || changes.length > 32) throw Error('Bad input');
  let rows = fixture['team-items'];
  let revision = 0;
  const results = [];
  for (const change of changes) {
    const next = changeRoster(rows, change, revision);
    rows = next.rows;
    if (['transferred', 'renumbered'].includes(next.result.code)) revision++;
    results.push(next.result);
  }
  return {
    revision,
    results,
    items: rows,
    match: await matchView(fixture, rows, directory),
  };
}

// [example:entry]
export function entryKey(): ComKey<'entry', 'statement', 'account'> {
  return {
    kt: 'entry',
    pk: 0,
    loc: [
      { kt: 'statement', lk: '2026-11' },
      { kt: 'account', lk: 'acct-7' },
    ],
  };
}
// [/example]

function ledger(fixture: Fixtures, request: Document, directory: boolean) {
  const rows = fixture['ledger-items'];
  const query = request.query === undefined ? fixture['ledger-query'] : request.query;
  const account = request.owner === false ? 'acct-8' : 'acct-7';
  // [example:ledger]
  function visible(key: Key) {
    if (key.kt === 'merchant') return directory;
    return (key.loc?.at(-1)?.lk ?? key.pk) === account;
  }
  const graph = readers(fixture['ledger-schema'], rows, visible);
  return graph.query(query);
  // [/example]
}

function address(fixture: Fixtures) {
  const store = index(fixture['directory-items']);
  // [example:address]
  const alex: PriKey<'user'> = { kt: 'user', pk: 'u-42' };
  const home: ComKey<'address', 'user'> = {
    kt: 'address',
    pk: 'home',
    loc: [{ kt: 'user', lk: alex.pk }],
  };
  const membership: ComKey<'membership', 'team'> = {
    kt: 'membership',
    pk: 'alex-morgan',
    loc: [{ kt: 'team', lk: 'team-9' }],
  };
  const profile = store.get(identity(alex));
  const location = store.get(identity(home));
  const role = store.get(identity(membership));
  // [/example]
  if (
    !profile ||
    !location ||
    !role?.refs?.user ||
    identity(role.refs.user.key) !== identity(alex)
  )
    throw Error('Invalid membership');
  return { user: profile.name, home: location.city, membership, role: role.role };
}

function edit(fixture: Fixtures) {
  const store = index(fixture['ledger-items']);
  const token = identity(entryKey());
  // [example:edit]
  const current = store.get(token);
  if (!current || !record(current.events)) throw Error('Missing entry');
  const updated = { at: '2026-11-15T09:00:00.000Z' };
  const events = { ...current.events, updated };
  store.set(token, { ...current, category: 'reference', events });
  // [/example]
  return store.get(token);
}

export function copy(source: Map<string, Row>, target: Map<string, Row>, key: Key) {
  // [example:copy]
  const token = identity(key);
  const original = source.get(token);
  if (!original || identity(original.key) !== token) throw Error('Missing entry');
  const created = !target.has(token);
  if (created) target.set(token, structuredClone(original));
  const snapshot = JSON.stringify(original);
  if (
    JSON.stringify(target.get(token)) !== snapshot ||
    JSON.stringify(source.get(token)) !== snapshot
  )
    throw Error('Conflict');
  return created;
  // [/example]
}

export async function run(fixture: Fixtures, request: Document) {
  const directory = request.directory === undefined ? true : request.directory;
  if (
    typeof directory !== 'boolean' ||
    (request.owner !== undefined && typeof request.owner !== 'boolean')
  )
    throw Error('Bad policy');
  switch (request.task) {
    case 'team':
      return team(fixture, request, directory);
    case 'key':
      return registration('harbor', 0);
    case 'entry':
      return entryKey();
    case 'ledger':
      return ledger(fixture, request, directory);
    case 'address':
      return address(fixture);
    case 'edit':
      return edit(fixture);
    case 'copy': {
      const key = entryKey();
      const source = index(fixture['ledger-items']);
      const target = new Map<string, Row>();
      return {
        created: copy(source, target, key),
        retry: copy(source, target, key),
        key,
      };
    }
    default:
      throw Error('Unknown task');
  }
}
