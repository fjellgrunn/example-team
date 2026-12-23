import assert from 'node:assert/strict';
import { mkdtemp, rm } from 'node:fs/promises';
import { tmpdir } from 'node:os';
import { join } from 'node:path';
import { createContainedFilesystemLibrary2 } from '@fjell/lib-fs';
import type { Item } from '@fjell/types';
import { identity } from './vendor/graph-api/index.js';
import { index, registration, type Fixtures } from './team.js';

type Signing = Item<'registration', 'season', 'team'> & { shirt: number };

export async function exercise(fixture: Fixtures) {
  const folder = await mkdtemp(join(tmpdir(), 'fjell-cup-'));
  try {
    const key = registration('harbor', 0);
    const row = index(fixture['team-items']).get(identity(key));
    assert(row);
    const item: Signing = JSON.parse(JSON.stringify(row), (name, value) =>
      name === 'at' && value ? new Date(value) : value,
    );
    const library = createContainedFilesystemLibrary2<
      Signing,
      'registration',
      'season',
      'team'
    >('registration', ['season', 'team'], ['registrations', 'seasons', 'teams'], {
      globalDirectory: folder,
      autoCreateDirectories: true,
    });
    // [example:files]
    const store = library.operations;
    await store.create(item, { key });
    const saved = await store.get(key);
    assert.equal(saved?.shirt, 7);
    // [/example]
    await assert.rejects(
      store.create({ ...item, shirt: 8 }, { key }),
      (error: unknown) =>
        error instanceof Error &&
        error.cause instanceof Error &&
        'code' in error.cause &&
        error.cause.code === 'EEXIST',
    );
    assert.equal((await store.get(key))?.shirt, 7);
    await store.update(key, { shirt: 8 });
    assert.equal((await store.get(key))?.shirt, 8);
    await store.remove(key);
    assert.equal(await store.get(key), null);
    return { key, duplicate: 'rejected', shirt: 8, removed: true };
  } finally {
    await rm(folder, { recursive: true, force: true });
  }
}
