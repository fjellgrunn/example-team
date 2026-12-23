import type { ComKey, LocKey, PriKey } from '@fjell/types';

/** A dynamic view of Fjell's literal key types. The schema checks the tuple at runtime. */
export type Key =
  | PriKey<string>
  | (Pick<ComKey<string, string>, 'kt' | 'pk'> & { readonly loc: readonly LocKey<string>[] });

export class GraphError extends Error {
  constructor(readonly code: 'INVALID_QUERY' | 'BUDGET' | 'BAD_READER') {
    super(code);
    this.name = 'GraphError';
  }
}

export function check(
  condition: unknown,
  code: GraphError['code'] = 'INVALID_QUERY',
): asserts condition {
  if (!condition) throw new GraphError(code);
}

export function record(value: unknown): value is Record<string, unknown> {
  if (value === null || typeof value !== 'object' || Array.isArray(value)) return false;
  const proto = Object.getPrototypeOf(value);
  return proto === Object.prototype || proto === null;
}

export function name(value: unknown): value is string {
  return (
    typeof value === 'string' &&
    /^[a-zA-Z][a-zA-Z0-9_-]{0,63}$/.test(value) &&
    !Object.hasOwn(Object.prototype, value) &&
    value !== 'prototype'
  );
}

export function id(value: unknown): value is string | number {
  return typeof value === 'string'
    ? value.length > 0 &&
        value.length <= 512 &&
        Array.from(value).length <= 256 &&
        !/[\ud800-\udfff]/u.test(value)
    : typeof value === 'number' && Number.isSafeInteger(value);
}

export function isKey(input: unknown): input is Key {
  if (
    !record(input) ||
    !Object.hasOwn(input, 'kt') ||
    !Object.hasOwn(input, 'pk') ||
    !name(input.kt) ||
    !id(input.pk)
  )
    return false;
  const loc: unknown = input.loc;
  if (!Object.hasOwn(input, 'loc')) return Object.keys(input).length === 2 && loc === undefined;
  if (!Array.isArray(loc) || loc.length < 1 || loc.length > 5 || Object.keys(input).length !== 3)
    return false;
  for (const part of loc) {
    if (
      !record(part) ||
      Object.keys(part).length !== 2 ||
      !Object.hasOwn(part, 'kt') ||
      !Object.hasOwn(part, 'lk') ||
      !name(part.kt) ||
      !id(part.lk)
    )
      return false;
  }
  return true;
}

/** Stable across object property order. Unlike a URL, this distinguishes 0 from "0". */
export function identity(key: Key): string {
  check(isKey(key));
  return JSON.stringify([key.kt, key.pk, ...(key.loc ?? []).map(({ kt, lk }) => [kt, lk])]);
}

export function parent(key: Key): Key | null {
  check(isKey(key));
  if (!key.loc) return null;
  const [first, ...rest] = key.loc;
  check(first);
  const result = { kt: first.kt, pk: first.lk };
  return rest.length ? { ...result, loc: rest } : result;
}

/** Locations for *children* of the supplied key, nearest parent first. */
export function childLocations(key: Key): LocKey<string>[] {
  check(isKey(key) && (key.loc?.length ?? 0) < 5);
  return [{ kt: key.kt, lk: key.pk }, ...(key.loc ?? [])];
}
