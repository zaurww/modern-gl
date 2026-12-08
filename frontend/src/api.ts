/** What `/api/c/<company>/<page>` answers: a report of `reporting.answers` and the page around. */
import type { Period } from "./address.ts";

export type Pair = { debit: string; credit: string };
export type Sums = { opening: Pair; turnover: Pair; closing: Pair };
export type Row = Sums & { code: string; name: string; group: boolean; depth: number };
export type Labels = Record<string, string>;

export type Answer = {
  language: string;
  company: string;
  many: boolean; // there are other companies to go back to
  period: Period;
  books: { code: string; name: string }[]; // empty: no parallel books
  labels: Labels;
};

export type TrialBalance = Answer & { rows: Row[]; total: Sums };

export type CardLine = Pair & {
  date: string;
  document: number;
  memo: string;
  corr_account: string;
  balance: string;
};

export type AccountCard = Answer & {
  card: {
    account: string;
    opening_balance: string;
    closing_balance: string;
    lines: CardLine[];
    left_out: number;
  };
};

export class Problem extends Error {
  constructor(message: string, readonly labels: Labels) {
    super(message);
  }
}

/** The figures of the page at `path` (`/c/<company>/<page>`) with the address' query. */
export async function load(path: string, search: string, signal: AbortSignal): Promise<Answer> {
  const response = await fetch(`/api${path}${search}`, { signal });
  const data = await response.json();
  if (!response.ok) throw new Problem(data.error, data.labels ?? {});
  return data as Answer;
}

export type JournalLine = {
  number: number;
  date: string;
  memo: string;
  status: string;
  draft: boolean;
  total: string;
};

export type Journal = Answer & { documents: JournalLine[]; left_out: number };

export type Side = { account: string; subconto: string[] };
export type Posting = { debit: Side; credit: Side; amount: string; memo: string };

export type Document = Answer & {
  document: { number: number; date: string; memo: string; postings: Posting[] };
};
