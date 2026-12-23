import { readFileSync } from 'node:fs';
import { run, type Fixtures } from './team.js';

function json(name: string) {
  return JSON.parse(
    readFileSync(new URL(`../fixtures/${name}.json`, import.meta.url), 'utf8'),
  );
}

const fixtures: Fixtures = {
  demo: json('demo'),
  'directory-items': json('directory-items'),
  'team-items': json('team-items'),
  'team-schema': json('team-schema'),
  'team-query': json('team-query'),
  'ledger-items': json('ledger-items'),
  'ledger-schema': json('ledger-schema'),
  'ledger-query': json('ledger-query'),
};
const task = process.argv[2] ?? 'demo';
const input =
  task === '--json'
    ? JSON.parse(readFileSync(0, 'utf8'))
    : task === 'demo' || task === 'team'
      ? fixtures.demo
      : { task };
// The duplicate test intentionally triggers a storage error. Keep stdout machine-readable.
if (task === 'files') process.env.LOG_LEVEL ??= 'CRITICAL';
const output =
  task === 'files'
    ? await (await import('./files.js')).exercise(fixtures)
    : await run(fixtures, input);
console.log(JSON.stringify(output, null, 2));
