/** A line of the bank split into parts (D283), as the server reads and takes it. */
import { get, post } from "../../shared/api/http.ts";
import type { LineAccount, LineValue } from "./api.ts";

/** A part of a statement's line split (D283): its account, analytics,
 * e-qaimə, amount ("600.00") and what it pays. */
export type SplitPart = {
  account: LineAccount | null; analytics: LineValue | null; invoice: string; amount: string; memo: string;
};
export type LineParts = {
  number: number; date: string; direction: "in" | "out"; total: string;
  counterparty: LineValue | null; parts: SplitPart[];
};

export const lineParts = (company: string, key: string, number: number) =>
  get<LineParts>(company, `bank/${key}/parts`, { number: String(number) });

/** A part as the server takes it: ids, not what the page shows. */
export type SentPart = {
  account: number | null; bank: number | null; analytics: number | null; invoice: string; amount: string; memo: string;
};
export const sentParts = (parts: SplitPart[]): SentPart[] => parts.map((p) => ({
  account: p.account?.account ?? null, bank: p.account?.bank ?? null, analytics: p.analytics?.id ?? null,
  invoice: p.invoice, amount: p.amount, memo: p.memo,
}));

/** The parts saved: the line keeps the bank's amount, day and reference. `andPost` — a
 * draft answered: posted with its parts, or `message` says why it is a draft still. */
export const splitLine = (company: string, key: string, number: number, parts: SplitPart[], andPost = false) =>
  post<{ done: true; message?: string }>(company, `bank/${key}/split`, { number, parts: sentParts(parts), post: andPost });
