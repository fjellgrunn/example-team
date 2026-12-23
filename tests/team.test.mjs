import { test } from 'node:test';
import assert from 'node:assert/strict';
import { readFileSync } from 'node:fs';
import { run, registration, index, entryKey, copy } from '../dist/team.js';
import { identity } from '../dist/vendor/graph-api/index.js';

const fixtures = {};
for (const name of [
  'team-items',
  'directory-items',
  'team-schema',
  'team-query',
  'ledger-items',
  'ledger-schema',
  'ledger-query',
  'demo',
]) {
  fixtures[name] = JSON.parse(
    readFileSync(new URL(`../fixtures/${name}.json`, import.meta.url)),
  );
}
const move = fixtures.demo.changes[1];
const team = (changes = [], directory = true) =>
  run(fixtures, { task: 'team', changes, directory });

test('Reused local IDs are distinct and transfers retain the kickoff record', async () => {
  const before = await team();
  const after = await run(fixtures, fixtures.demo);
  assert.deepEqual(after.match, before.match);
  assert.deepEqual(
    after.results.map((r) => r.code),
    ['taken', 'transferred', 'stale', 'renumbered'],
  );
  assert.equal(after.revision, 2);
  const rows = index(after.items);
  const harbor = rows.get(identity(registration('harbor', 0)));
  const summit = rows.get(identity(registration('summit', 0)));
  const later = rows.get(identity(registration('summit', 4)));
  assert.notDeepEqual(harbor.refs, summit.refs);
  assert.deepEqual(harbor.refs, later.refs);
  assert.equal(later.start, harbor.end);
  assert.equal(later.shirt, 11);
  assert.equal(harbor.shirt, 7);
  assert.equal(rows.get(identity({ ...harbor.key, pk: '0' })), undefined);
  assert.equal(
    rows.get(identity({ ...harbor.key, loc: [...harbor.key.loc].reverse() })),
    undefined,
  );
  assert.deepEqual(before, await team());
});

test('Rejected or repeated updates leave no partial changes', async () => {
  const before = await team();
  const changes = [
    {},
    { ...move, shirt: 7 },
    { ...move, to: 'harbor', shirt: 7 },
    { ...move, revision: 2 },
    { ...move, shirt: '7' },
    { ...move, player: 'ghost' },
  ];
  const result = await team(changes);
  assert.deepEqual(result.items, before.items);
  assert.deepEqual(
    result.results.map((r) => r.code),
    ['invalid', 'taken', 'unchanged', 'stale', 'invalid', 'absent'],
  );
  assert.deepEqual((await team([move, move])).items, (await team([move])).items);
  assert.equal(
    (await team([{ ...move, to: 'harbor' }])).items.length,
    before.items.length,
  );
  await assert.rejects(team(new Array(33).fill(move)));
});

test('Visibility applies to roots and to separate references', async () => {
  assert.equal(await run(fixtures, { task: 'ledger', owner: false }), null);
  const denied = await team([], false);
  assert.doesNotMatch(JSON.stringify(denied.match), /Solberg/);
  const results = await run(fixtures, { task: 'ledger', directory: false });
  assert.doesNotMatch(JSON.stringify(results), /North Pier/);
  await assert.rejects(
    run(fixtures, {
      task: 'ledger',
      query: { root: entryKey(), select: ['internalNote'] },
    }),
  );
});

test('A checked copy protects a different destination and retains the original', async () => {
  const src = index(fixtures['ledger-items']);
  const dst = new Map();
  const key = entryKey();
  assert.equal(copy(src, dst, key), true);
  assert.equal(copy(src, dst, key), false);
  dst.get(identity(key)).category = 'other';
  assert.throws(() => copy(src, dst, key), /Conflict/);
  assert.equal(src.get(identity(key)).category, 'books');
  assert.equal(dst.get(identity(key)).category, 'other');
  assert.equal((await run(fixtures, { task: 'edit' })).amountMinor, -1250);
});
