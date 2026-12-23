import { run } from '../typescript/team.ts';
import directoryItems from '../fixtures/directory-items.json';
import teamItems from '../fixtures/team-items.json';
import teamSchema from '../fixtures/team-schema.json';
import teamQuery from '../fixtures/team-query.json';
import ledgerItems from '../fixtures/ledger-items.json';
import ledgerSchema from '../fixtures/ledger-schema.json';
import ledgerQuery from '../fixtures/ledger-query.json';

const fixture = {
  'team-items': teamItems,
  'directory-items': directoryItems,
  'team-schema': teamSchema,
  'team-query': teamQuery,
  'ledger-items': ledgerItems,
  'ledger-schema': ledgerSchema,
  'ledger-query': ledgerQuery,
};

export function execute(request) {
  return run(fixture, request);
}
