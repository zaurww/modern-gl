/** Which rows of the trial balance are open and by what (D190), and what was read for them.
 * A row is named by its account and the steps to it: `["531", [["sc1", 7]]]`. */
import { loadSplit, type Split, type Step } from "./api.ts";
import type { Period } from "../../shared/lib/address.ts";

export type Node = { account: string; steps: Step[] };

export const keyOf = (node: Node) => JSON.stringify([node.account, node.steps]);

export function nodeOf(key: string): Node {
  const [account, steps] = JSON.parse(key) as [string, Node["steps"]];
  return { account, steps };
}

/** The address of what was read: the period, the book, the row and the kind. */
export const readKey = (period: Period, node: Node, by: string) =>
  JSON.stringify([period.from, period.to, period.book, node.account, node.steps, by]);

export type Read = Split | "loading" | { error: string };

export function read(company: string, period: Period, node: Node, by: string): Promise<Read> {
  return loadSplit(company, {
    ...period,
    account: node.account,
    steps: JSON.stringify(node.steps),
    by,
  }).catch((e: Error) => ({ error: e.message }));
}
