/** What `/api/c/<company>/<page>` answers: a report of `reporting.answers` and the page around. */
import type { Period } from "./address.ts";
import type { Form } from "./entryModel.ts";

export type Pair = { debit: string; credit: string };
export type Sums = { opening: Pair; turnover: Pair; closing: Pair };
export type Row = Sums & { code: string; name: string; group: boolean; depth: number; kinds: Kind[] };
export type Labels = Record<string, string>;

export type Answer = {
  language: string;
  company: string;
  many: boolean; // there are other companies to go back to
  period: Period;
  books: { code: string; name: string }[]; // empty: no parallel books
  labels: Labels;
  writable: boolean; // started with --write: the journal's documents can be entered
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
    subconto_names?: string[]; // the card of one counterparty (contract)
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
  document: { number: number; date: string; memo: string; status: string; postings: Posting[] };
  form: Form | null; // a draft the entry form edits
};

/** What a row can be split by (D190): a subconto position, the corr accounts, the months. */
export type Kind = { kind: string; name: string };
export type StepValue = number | string | null;
export type Step = [string, StepValue];
/** What the card of a split row is opened for: the counterparty (contract), a month's dates. */
export type CardOf = { subconto: (number | null)[]; from: string; to: string };
export type SplitRow = Sums & {
  kind: string;
  value: StepValue;
  code: string;
  name: string;
  kinds: Kind[];
  card: CardOf;
};
export type Split = { account: string; steps: Step[]; by: string; rows: SplitRow[]; left_out: number };

/** The rows under a row of the trial balance: `/api/c/<company>/split`. */
export async function loadSplit(company: string, query: Record<string, string>): Promise<Split> {
  const search = new URLSearchParams(query).toString();
  const response = await fetch(`/api/c/${encodeURIComponent(company)}/split?${search}`);
  const data = await response.json();
  if (!response.ok) throw new Problem(data.error, data.labels ?? {});
  return data as Split;
}

/** What a cell of the entry form offers for the text typed (`/api/c/<company>/choices`). */
export async function choices<T>(company: string, query: Record<string, string>, signal: AbortSignal): Promise<T[]> {
  const search = new URLSearchParams(query).toString();
  const response = await fetch(`/api/c/${encodeURIComponent(company)}/choices?${search}`, { signal });
  if (!response.ok) return [];
  return (await response.json()).items as T[];
}

/** The form sent: the document's number, or why it was not saved. */
export async function saveDocument(company: string, body: object): Promise<number> {
  const response = await fetch(`/api/c/${encodeURIComponent(company)}/doc`, {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify(body),
  });
  const data = await response.json().catch(() => ({ error: response.statusText }));
  if (!response.ok) throw new Problem(data.error, data.labels ?? {});
  return data.number as number;
}
