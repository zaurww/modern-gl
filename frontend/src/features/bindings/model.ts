/** What the page holds of the blocks: the rows as shown, what was changed, what is open. */
import type { Account, Block, Group, Row } from "./api.ts";


/** The block with the account of one row changed: said by the company, or given back to
 * the program (the row's state without an account). */
export function picked(block: Block, key: string, account: Account | null): Block {
  return {
    ...block,
    groups: block.groups.map((g) => ({
      ...g,
      rows: g.rows.map((r) => (r.key === key ? { ...r, account, state: account ? "set" : r.without } : r)),
    })),
  };
}

/** What a block sends: the rows changed, each by its key. */
export function rowsOf(block: Block, changed: ReadonlySet<string>): Record<string, number | null> {
  const rows = block.groups.flatMap((g) => g.rows).filter((r) => changed.has(r.key));
  return Object.fromEntries(rows.map((r) => [r.key, r.account?.id ?? null]));
}

/** A block has something to show: a group with a row. */
export const shown = (block: Block) => block.groups.some((g) => g.rows.length > 0);

/** How many rows of a group are in each state. */
export function counts(group: Group): Record<Row["state"], number> {
  const found = { set: 0, auto: 0, ask: 0 };
  for (const r of group.rows) found[r.state] += 1;
  return found;
}

/** A group opens by itself when something in it is the company's or waits for an answer;
 * the first of a block — always: a page of folded rows says nothing. */
export const opens = (group: Group, first: boolean) => first || group.rows.some((r) => r.state !== "auto");
