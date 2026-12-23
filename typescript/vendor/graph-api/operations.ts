import type { ItemTypeArray, ItemKey, ItemQuery, LocKeyArray, OrderBy } from '@fjell/types';
import { check, childLocations, identity, parent, type Key } from './key.js';
import { matches, type Row, type Source } from './schema.js';

/** Bridge a scoped Fjell library, client or cache. For large fan-outs, supply batch readers instead. */
export function fromOperations<
  C,
  S extends string,
  L1 extends string = never,
  L2 extends string = never,
  L3 extends string = never,
  L4 extends string = never,
  L5 extends string = never,
>(
  coordinate: ItemTypeArray<S, L1, L2, L3, L4, L5>,
  resolve: (context: C) => {
    get(key: ItemKey<S, L1, L2, L3, L4, L5>): Promise<Row | null>;
    all(
      query: ItemQuery,
      locations: LocKeyArray<L1, L2, L3, L4, L5>,
      options: { limit: number; offset: number },
    ): Promise<{ items: Row[]; metadata: { hasMore: boolean } }>;
  },
  orderBy: readonly OrderBy[],
): Pick<Source<C>, 'parents' | 'getMany' | 'children'> {
  const [type, ...parents] = coordinate;
  check(orderBy.length > 0);
  return {
    parents,
    async getMany(keys, context) {
      const operations = resolve(context);
      const rows: Row[] = [];
      for (const key of keys) {
        check(matches(key, type, parents), 'BAD_READER');
        // The runtime coordinate check establishes the literal tuple TypeScript erased.
        const row = await operations.get(key as ItemKey<S, L1, L2, L3, L4, L5>);
        if (row !== null) {
          check(
            matches(row?.key, type, parents) && identity(row.key) === identity(key),
            'BAD_READER',
          );
          rows.push(row);
        }
      }
      return rows;
    },
    async children(keys, { limit, offset, where }, context) {
      const operations = resolve(context);
      const rows: Row[] = [];
      for (const key of keys) {
        const loc = childLocations(key);
        check(
          parents.length === loc.length && parents.every((p, i) => p === loc[i]?.kt),
          'BAD_READER',
        );
        const conditions = Object.entries(where).map(([column, value]) => ({
          column,
          operator: '==' as const,
          value,
        }));
        const query: ItemQuery = { orderBy: [...orderBy] };
        if (conditions.length) query.compoundCondition = { compoundType: 'AND', conditions };
        const { items, metadata } = await operations.all(
          query,
          loc as LocKeyArray<L1, L2, L3, L4, L5>,
          { limit, offset },
        );
        check(
          Array.isArray(items) &&
            items.length <= limit &&
            typeof metadata?.hasMore === 'boolean' &&
            (!metadata.hasMore || items.length === limit),
          'BAD_READER',
        );
        for (const row of items) {
          check(matches(row?.key, type, parents), 'BAD_READER');
          const owner: Key | null = parent(row.key);
          check(owner && identity(owner) === identity(key), 'BAD_READER');
          rows.push(row);
        }
      }
      return rows;
    },
  };
}
