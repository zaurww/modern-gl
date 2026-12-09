/** «Банк» as the server reads it (`web/bank.py`): accounts by group, the statements of one,
 * a statement with its lines. Amounts are text in the account's currency ("1200.50"). */
import type { Answer } from "../../shared/api/answer.ts";
import { post } from "../../shared/api/http.ts";

export type Tone = "green" | "amber" | "red" | null;

export type BankAccount = {
  key: string; // "21-41": the GL account and the element of the bank account directory
  title: string;
  code: string;
  currency: string; // "" — manat
  balance: string;
  last: string | null;
  unchecked: number;
  differences: number;
  closed: boolean;
  cash: boolean;
  checks: string; // how far it agrees with the bank, in words
  tone: Tone;
};

export type BankAccounts = Answer & { groups: { kind: string; name: string; accounts: BankAccount[] }[] };

export type Place = { key: string; title: string; code: string; currency: string; cash: boolean };

export type BankStatement = {
  from: string;
  to: string;
  opening: string;
  in: string;
  out: string;
  closing: string;
  lines: number;
  drafts: number;
  bank_closing: string | null;
  difference: string | null;
  status: "open" | "ok" | "diff";
  words: string;
  tone: Tone;
};

export type BankStatements = Answer & { account: Place; statements: BankStatement[] };

export type StatementLine = {
  number: number | null; // null — a line of the bank deleted (D243)
  date: string;
  memo: string;
  status: string;
  in: string;
  out: string;
  balance: string | null; // null — a draft: it does not move the balance
  counterparty: string;
  corr: string;
  checked: boolean;
  note: string;
  duplicate: boolean;
};

type Period = { from: string; to: string };

export type OneStatement = Answer & {
  account: Place;
  before: Period | null; // the statement before it (Alt+←), null — none
  after: Period | null;
  statement: Partial<BankStatement> & { from: string; to: string; opening: string; closing: string; lines: StatementLine[] };
};

/** A statement file sent: its name and bytes in base64 (the browser keeps them between steps). */
export type SentFile = { name: string; data: string };

export type FileAccount = {
  iban: string;
  name: string; // the file's name
  about: string; // "Kapital Bank · AZ… · AZN · 01.08–05.08.2026"
  choices: { key: string; label: string }[]; // "new" — the account the file brings
  none: string; // said when there is nothing to choose
  chosen: string | null;
};

export type FileRow = {
  reference: string;
  ticked: boolean | null; // null — nothing to tick: in the books already, or written
  date: string;
  name: string;
  tin: string;
  in: string;
  out: string;
  becomes: string;
  state: string;
  tone: "amber" | "red" | "muted" | null;
  number: number | null; // its document, once written
};

export type FilesAnswer = {
  files: FileAccount[];
  errors: string[]; // the files not read
  rows: FileRow[];
  summary: string;
  notes: string[]; // no rate of the Central Bank, e-qaimə not loaded
  balances: string;
  differs: boolean;
  canWrite: boolean;
  written?: boolean;
};

export type FilesRequest = {
  files: SentFile[];
  account?: string; // the account the page was opened from
  places?: Record<string, string> | null; // IBAN -> account key; null — the program's choice
  take?: string[] | null; // the references ticked; null — all
  post?: boolean;
};

/** What loading the files would do (nothing written). */
export const checkFiles = (company: string, body: FilesRequest, signal: AbortSignal) =>
  post<FilesAnswer>(company, "bank/file/check", body, signal);

/** The lines ticked into the books: posted when sure (`post`), or all drafts. */
export const loadFiles = (company: string, body: FilesRequest) => post<FilesAnswer>(company, "bank/file", body);
