import { check, identity, parent, type Key } from './key.js';
import {
  compile,
  MAX_OFFSET,
  matches,
  scalar,
  validate,
  type Node,
  type Options,
  type Plan,
  type Row,
} from './schema.js';

export { GraphError, childLocations, identity, isKey, parent, type Key } from './key.js';
export type { Link, Node, Options, Page, Query, Row, Scalar, Selection, Source } from './schema.js';

function project<C>(row: Row, plan: Plan<C>): Node {
  const fields: Node['fields'] = {};
  for (const field of plan.fields) {
    const value = row[field];
    check(Object.hasOwn(row, field) && scalar(value), 'BAD_READER');
    fields[field] = value;
  }
  return { key: structuredClone(row.key), fields, edges: {} };
}

/** Create once with trusted resolvers. Each query gets a fresh authorization and result scope. */
export function createGraph<C>(options: Options<C>) {
  validate(options);

  async function query(input: unknown, context: C): Promise<Node | null> {
    const { root, plan } = compile(options, input);

    async function load(keys: Key[], target: Plan<C>): Promise<Map<string, Row>> {
      const requested = new Map<string, Key>();
      for (const key of keys) {
        check(matches(key, target.type, target.source.parents), 'BAD_READER');
        requested.set(identity(key), key);
      }
      for (const [token, key] of requested) {
        if ((await options.canRead(key, context)) !== true) requested.delete(token);
      }
      const found = new Map<string, Row>();
      if (!requested.size) return found;
      const rows = await target.source.getMany([...requested.values()], context);
      check(Array.isArray(rows) && rows.length <= requested.size, 'BAD_READER');
      for (const row of rows) {
        check(matches(row?.key, target.type, target.source.parents), 'BAD_READER');
        const token = identity(row.key);
        check(requested.has(token) && !found.has(token), 'BAD_READER');
        found.set(token, row);
      }
      return found;
    }

    async function children(rows: Row[], target: Plan<C>): Promise<Map<string, Row[]>> {
      const parents = new Map(rows.map((row) => [identity(row.key), row.key]));
      const groups = new Map<string, Row[]>();
      const seen = new Set<string>();
      const { page, source } = target;
      check(source.children, 'BAD_READER');
      const batch = await source.children([...parents.values()], structuredClone(page), context);
      check(Array.isArray(batch) && batch.length <= parents.size * page.limit, 'BAD_READER');
      for (const row of batch) {
        check(matches(row?.key, target.type, source.parents), 'BAD_READER');
        const token = identity(row.key);
        const owner = parent(row.key);
        check(owner && !seen.has(token), 'BAD_READER');
        seen.add(token);
        const group = identity(owner);
        check(
          parents.has(group) && (await options.canRead(row.key, context)) === true,
          'BAD_READER',
        );
        for (const [field, expected] of Object.entries(page.where)) {
          check(Object.hasOwn(row, field) && row[field] === expected, 'BAD_READER');
        }
        const items = groups.get(group) ?? [];
        check(items.length < page.limit, 'BAD_READER');
        items.push(row);
        groups.set(group, items);
      }
      return groups;
    }

    async function expand(rows: Row[], current: Plan<C>): Promise<Node[]> {
      if (rows.length === 0) return [];
      const nodes = rows.map((row) => project(row, current));
      for (const { label, link, plan: target } of current.edges) {
        let groups: Row[][];
        if (link.kind === 'children') {
          const byParent = await children(rows, target);
          groups = rows.map((row) => byParent.get(identity(row.key)) ?? []);
        } else {
          const keys = rows.map((row) => {
            if (link.kind === 'parent') return parent(row.key);
            const ref =
              row.refs && Object.hasOwn(row.refs, link.ref) ? row.refs[link.ref] : undefined;
            if (ref === undefined) return null;
            check(ref?.key, 'BAD_READER');
            // Even a populated reference goes back through the target's policy and reader.
            return ref.key;
          });
          const found = await load(
            keys.filter((key): key is Key => key !== null),
            target,
          );
          groups = keys.map((key) => {
            const row = key && found.get(identity(key));
            return row ? [row] : [];
          });
        }
        const take = target.page.limit - 1;
        // Never advertise an offset the next request cannot use. A last page
        // at the boundary is valid, but a deeper scan needs a narrower query.
        if (target.page.offset + take > MAX_OFFSET) {
          check(
            groups.every((group) => group.length <= take),
            'BUDGET',
          );
        }
        const projected = await expand(
          groups.flatMap((group) => group.slice(0, take)),
          target,
        );
        let start = 0;
        for (const [index, group] of groups.entries()) {
          const end = start + Math.min(group.length, take);
          nodes[index]!.edges[label] = {
            nodes: projected.slice(start, end),
            nextOffset: group.length > take ? target.page.offset + take : null,
          };
          start = end;
        }
      }
      return nodes;
    }

    const row = (await load([root], plan)).get(identity(root));
    if (!row) return null;
    const [result] = await expand([row], plan);
    return result ?? null;
  }
  return { query };
}
export { fromOperations } from './operations.js';
