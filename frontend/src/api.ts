/** What `/api/c/<company>/osv` answers: `reporting.answers.trial_balance` and the page around. */
import type { Period } from "./address.ts";

export type Pair = { debit: string; credit: string };
export type Sums = { opening: Pair; turnover: Pair; closing: Pair };
export type Row = Sums & { code: string; name: string; group: boolean; depth: number };
export type Labels = Record<string, string>;

export type TrialBalance = {
  language: string;
  company: string;
  many: boolean; // there are other companies to go back to
  period: Period;
  books: { code: string; name: string }[]; // empty: no parallel books
  labels: Labels;
  rows: Row[];
  total: Sums;
};

export class Problem extends Error {
  constructor(message: string, readonly labels: Labels) {
    super(message);
  }
}

export async function trialBalance(company: string, search: string, signal: AbortSignal) {
  const response = await fetch(`/api/c/${encodeURIComponent(company)}/osv${search}`, { signal });
  const data = await response.json();
  if (!response.ok) throw new Problem(data.error, data.labels);
  return data as TrialBalance;
}
