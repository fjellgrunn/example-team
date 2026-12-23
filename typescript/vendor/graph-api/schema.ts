import { check, id, isKey, name, record, type Key } from './key.js';
export const MAX_OFFSET = 1_000_000;

export type Scalar = string | number | boolean | null;
export interface Row {
  readonly key: Key;
  readonly refs?: Readonly<Record<string, { readonly key: Key }>>;
  readonly [field: string]: unknown;
}
export type Link =
  | { kind: 'children'; target: string }
  | { kind: 'parent'; target: string }
  | { kind: 'ref'; target: string; ref: string };

export interface Page {
  /** Fetch at most this many rows per parent, including one for has-more detection. */
  limit: number;
  offset: number;
  where: Readonly<Record<string, Scalar>>;
}

export interface Source<Context> {
  /** Nearest parent first. Use an empty array for a primary item. */
  parents: readonly string[];
  fields: readonly string[];
  filters?: readonly string[];
  edges?: Readonly<Record<string, Link>>;
  /** Receives distinct keys. Omit unavailable rows. Output order is irrelevant. */
  getMany(keys: readonly Key[], context: Context): Promise<readonly Row[]>;
  /** Apply scope, equality filters, stable order and pagination per parent in this order. */
  children?(parents: readonly Key[], page: Page, context: Context): Promise<readonly Row[]>;
}

export interface Options<Context> {
  sources: Readonly<Record<string, Source<Context>>>;
  /** Authorize every key, including refs. Readers must also enforce scope in storage. */
  canRead(key: Key, context: Context): boolean | Promise<boolean>;
  maxWork?: number;
  maxDepth?: number;
}

export interface Selection {
  select: readonly string[];
  expand?: Readonly<
    Record<
      string,
      Selection & {
        limit?: number;
        offset?: number;
        where?: Readonly<Record<string, Scalar>>;
      }
    >
  >;
}
export interface Query extends Selection {
  root: Key;
}
export interface Node {
  key: Key;
  fields: Record<string, Scalar>;
  edges: Record<string, { nodes: Node[]; nextOffset: number | null }>;
}

export interface Plan<C> {
  type: string;
  source: Source<C>;
  fields: string[];
  edges: { label: string; link: Link; plan: Plan<C> }[];
  page: Page;
}

function uniqueNames(names: readonly string[]): boolean {
  return (
    Array.isArray(names) &&
    names.length <= 64 &&
    names.every(name) &&
    new Set(names).size === names.length
  );
}

export function matches(key: unknown, type: string, parents: readonly string[]): key is Key {
  return (
    isKey(key) &&
    key.kt === type &&
    (key.loc?.length ?? 0) === parents.length &&
    parents.every((kt, i) => key.loc?.[i]?.kt === kt)
  );
}

export function validate<C>({ sources, canRead, maxDepth = 5, maxWork = 500 }: Options<C>) {
  check(typeof canRead === 'function' && record(sources));
  check(Number.isSafeInteger(maxDepth) && maxDepth >= 0 && maxDepth <= 10);
  check(Number.isSafeInteger(maxWork) && maxWork > 0 && maxWork <= 10000);
  for (const [type, source] of Object.entries(sources)) {
    check(name(type) && typeof source.getMany === 'function');
    check(uniqueNames(source.fields) && uniqueNames(source.filters ?? []));
    check(source.fields.every((f) => !['key', 'refs', 'aggs', 'events'].includes(f)));
    check(source.filters?.every((f) => source.fields.includes(f)) ?? true);
    check(
      Array.isArray(source.parents) && source.parents.length <= 5 && source.parents.every(name),
    );
    for (const [label, link] of Object.entries(source.edges ?? {})) {
      const target = sources[link.target];
      check(name(label) && name(link.target) && Object.hasOwn(sources, link.target) && target);
      if (link.kind === 'ref') check(name(link.ref));
      else if (link.kind === 'children') {
        check(typeof target.children === 'function');
        check(JSON.stringify(target.parents) === JSON.stringify([type, ...source.parents]));
      } else {
        check(
          link.kind === 'parent' &&
            JSON.stringify(source.parents) === JSON.stringify([link.target, ...target.parents]),
        );
      }
    }
  }
}

export function scalar(value: unknown): value is Scalar {
  return (
    value === null ||
    typeof value === 'boolean' ||
    typeof value === 'string' ||
    (typeof value === 'number' && Number.isFinite(value))
  );
}

/** Compile untrusted JSON before invoking application code. Count each possible row, including lookahead. */
export function compile<C>(options: Options<C>, input: unknown): { root: Key; plan: Plan<C> } {
  const { sources, maxWork = 500, maxDepth = 5 } = options;
  let work = 1;
  function visit(
    type: string,
    spec: unknown,
    depth: number,
    width: number,
    many: boolean,
  ): Plan<C> {
    check(depth <= maxDepth, 'BUDGET');
    check(record(spec) && Object.hasOwn(sources, type));
    const source = sources[type];
    check(source);
    const allowed = ['select', 'expand'];
    if (!depth) allowed.push('root');
    if (many) allowed.push('limit', 'offset', 'where');
    check(Object.keys(spec).every((k) => allowed.includes(k)));
    check(
      Array.isArray(spec.select) &&
        uniqueNames(spec.select) &&
        spec.select.every((f) => source.fields.includes(f)),
    );
    const { limit = 10, offset = 0, where = {}, expand = {} } = spec;
    check(typeof limit === 'number' && Number.isSafeInteger(limit) && limit > 0 && limit <= 50);
    check(
      typeof offset === 'number' &&
        Number.isSafeInteger(offset) &&
        offset >= 0 &&
        offset <= MAX_OFFSET,
    );
    check(record(where) && record(expand));
    const filters: Record<string, Scalar> = {};
    for (const [field, value] of Object.entries(where)) {
      check(
        source.filters?.includes(field) &&
          (id(value) || typeof value === 'boolean' || value === null),
      );
      filters[field] = value;
    }
    const edges: Plan<C>['edges'] = [];
    for (const [label, child] of Object.entries(expand)) {
      check(name(label) && source.edges && Object.hasOwn(source.edges, label));
      const link = source.edges[label];
      check(link && record(child));
      const batch = link.kind === 'children';
      const take = batch ? (child.limit === undefined ? 10 : child.limit) : 1;
      check(typeof take === 'number' && Number.isSafeInteger(take) && take >= 1 && take <= 50);
      work += width * (take + Number(batch));
      check(work <= maxWork, 'BUDGET');
      edges.push({ label, link, plan: visit(link.target, child, depth + 1, width * take, batch) });
    }
    return {
      type,
      source,
      fields: [...spec.select],
      edges,
      page: { limit: limit + 1, offset, where: filters },
    };
  }
  check(record(input) && isKey(input.root));
  const root = structuredClone(input.root);
  const plan = visit(root.kt, input, 0, 1, false);
  check(matches(root, plan.type, plan.source.parents));
  return { root, plan };
}
