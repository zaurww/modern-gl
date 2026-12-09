/** «Банк» as the server reads it (`web/bank.py`): accounts by group, the statements of one,
 * a statement with its lines. Amounts are text in the account's currency ("1200.50"). */
import type { Answer } from "../../shared/api/answer.ts";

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
