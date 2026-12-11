/** What the user decided of the portal's operations before loading them (D290): the kinds
 * and accounts by group (a counterparty's money one way), the doubts answered, the
 * operations left out. Plain data: the page shows it, the request sends it. */
import type { ReviewGroup } from "./portalApi.ts";

export type Decisions = {
  kinds: Record<string, string>;
  accounts: Record<string, number>;
  confirmed: ReadonlySet<string>; // the groups' keys
  left: ReadonlySet<string>; // the operations' references
};

export const undecided: Decisions = { kinds: {}, accounts: {}, confirmed: new Set(), left: new Set() };

/** The decisions as text and back: kept while the page is away (another tab of the program),
 * so what the person answered is there on return. Text that is not decisions — undecided. */
export const written = (d: Decisions): string =>
  JSON.stringify({ kinds: d.kinds, accounts: d.accounts, confirmed: [...d.confirmed], left: [...d.left] });

export function read(text: string | null): Decisions {
  try {
    const d = JSON.parse(text ?? "");
    if (typeof d.kinds !== "object" || typeof d.accounts !== "object" || !d.kinds || !d.accounts) return undecided;
    return { kinds: d.kinds, accounts: d.accounts, confirmed: new Set<string>(d.confirmed), left: new Set<string>(d.left) };
  } catch {
    return undecided;
  }
}

const party = (key: string) => key.slice(0, key.lastIndexOf("|"));

/** The kind of the groups `keys`: the account follows it, the choice answers the doubt. The
 * same counterparty's money the other way keeps the kind it shows: the program would give
 * it the new one («as last time»), and nobody asked for that. */
export function withKind(d: Decisions, groups: ReviewGroup[], keys: string[], kind: string): Decisions {
  const kinds = { ...d.kinds }, accounts = { ...d.accounts };
  const parties = new Set(keys.map(party));
  for (const g of groups) {
    if (parties.has(party(g.key)) && !keys.includes(g.key) && g.kind && !kinds[g.key]) kinds[g.key] = g.kind;
  }
  for (const key of keys) {
    kinds[key] = kind;
    delete accounts[key];
  }
  return { ...d, kinds, accounts, confirmed: new Set([...d.confirmed, ...keys]) };
}

export function withAccount(d: Decisions, keys: string[], account: number): Decisions {
  const accounts = { ...d.accounts };
  for (const key of keys) accounts[key] = account;
  return { ...d, accounts, confirmed: new Set([...d.confirmed, ...keys]) };
}

export const withConfirmed = (d: Decisions, keys: string[]): Decisions =>
  ({ ...d, confirmed: new Set([...d.confirmed, ...keys]) });

/** The operations left out of the load, or taken back. */
export function withLeft(d: Decisions, references: string[], out: boolean): Decisions {
  const left = new Set(d.left);
  for (const r of references) {
    if (out) left.add(r);
    else left.delete(r);
  }
  return { ...d, left };
}

export type Show = "all" | "doubts" | "without";

/** The groups in the order they were first shown — a decision does not move a row from
 * under the hand — the doubtful (as first said) apart from the rest. */
export function arranged(groups: ReviewGroup[], first: { key: string; doubt: string }[], show: Show) {
  const at = new Map(first.map((g, i) => [g.key, i]));
  const asked = new Set(first.filter((g) => g.doubt).map((g) => g.key));
  const sorted = [...groups].sort((a, b) => (at.get(a.key) ?? first.length) - (at.get(b.key) ?? first.length));
  const shown = show === "without" ? sorted.filter((g) => g.without > 0) : sorted;
  return {
    doubts: shown.filter((g) => asked.has(g.key)),
    rest: show === "doubts" ? [] : shown.filter((g) => !asked.has(g.key)),
  };
}

/** Is the group still to be looked at: doubted, not answered, not wholly left out. */
export const waits = (g: ReviewGroup, d: Decisions) =>
  Boolean(g.doubt) && !d.confirmed.has(g.key) && !g.operations.every((r) => d.left.has(r));
