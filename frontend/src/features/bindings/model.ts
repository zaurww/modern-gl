/** What the page holds of the blocks: the rows as shown, and which blocks were touched. */
import type { Account, Block } from "./api.ts";

/** The block with the account of one row changed. */
export function picked(block: Block, key: string, account: Account | null): Block {
  return {
    ...block,
    groups: block.groups.map((g) => ({
      ...g,
      rows: g.rows.map((r) => (r.key === key ? { ...r, account } : r)),
    })),
  };
}

/** What a block sends: every row's account by its key. */
export function rowsOf(block: Block): Record<string, number | null> {
  return Object.fromEntries(block.groups.flatMap((g) => g.rows.map((r) => [r.key, r.account?.id ?? null])));
}

/** A block has something to show: a group with a row. */
export const shown = (block: Block) => block.groups.some((g) => g.rows.length > 0);
