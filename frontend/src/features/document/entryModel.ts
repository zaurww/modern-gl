/** The document the form edits (D259, a trial): its lines as the cells hold them, and the
 * body `POST /api/c/<company>/doc` takes. Nothing about accounting is decided here. */
import { toMinor } from "../../shared/lib/money.ts";
import type { Choice } from "../../shared/ui/Picker.tsx";
import { counts, currencyCells, namesInvoice } from "./lineCells.ts";

export type { Choice };
export type Position = { pos: number; kind: number; name: string; owner: number | null };
/** An account as the server gives it: its subconto, its currency mode (0 manat, 1 only in
 * a currency, 2 either) and whether it counts how many. */
export type AccountChoice = Choice & {
  short: string; // the name: an account is shown by name, not number (D276)
  group?: string; // the group it is in, said in grey
  subconto: Position[];
  currency: number;
  counted: boolean;
  invoice: boolean; // its lines may name an e-qaimə
};
/** An element: a USD bank account, a contract in EUR brings its currency. */
export type ValueChoice = Choice & { currency?: Choice | null };
export type Side = { account: AccountChoice | null; subconto: (ValueChoice | null)[] };
export type Line = {
  debit: Side;
  credit: Side;
  amount: string; // empty on a currency line: the server counts it at the rate
  memo: string;
  currency: Choice | null;
  currency_amount: string;
  rate: string; // empty: the day's
  quantity: string;
  invoice: string; // empty: none, or the one its companion lines name (the server says)
};

/** What the server gives the form: a new document (number null) or a draft's lines. */
export type Form = {
  number: number | null;
  posted?: boolean; // a posted document edited in place: saved by posting it again
  date: string;
  memo: string;
  lines: Partial<Line>[];
};

/** What the form holds and Ctrl+Z steps through: the head and the lines. */
export type Draft = { date: string; memo: string; lines: Line[] };

export const draftOf = (form: Form): Draft => ({
  date: form.date,
  memo: form.memo,
  lines: form.lines.length ? form.lines.map(lineOf) : [emptyLine()],
});

export const emptySide = (): Side => ({ account: null, subconto: [null, null, null] });
export const emptyLine = (): Line => ({
  debit: emptySide(), credit: emptySide(), amount: "", memo: "",
  currency: null, currency_amount: "", rate: "", quantity: "", invoice: "",
});
/** A line as the server (or a draft kept before) gave it: the cells it had not are empty. */
export const lineOf = (line: Partial<Line>): Line => ({ ...emptyLine(), ...line });

/** The side with another account: its elements go — they belong to the old one's kinds. */
export const withAccount = (account: AccountChoice | null): Side => ({ account, subconto: [null, null, null] });

/** The element the owner position holds: a contract list shows its counterparty's. */
export function ownerOf(side: Side, position: Position): number | null {
  return position.owner === null ? null : side.subconto[position.owner]?.id ?? null;
}

/** The sum of the form: an amount the server counted (a currency line) where none is typed. */
export function total(lines: Line[], counted: (row: number) => string | null = () => null): number | null {
  let sum = 0;
  for (const [row, line] of lines.entries()) {
    const minor = toMinor(line.amount || (counted(row) ?? ""));
    if (minor === null) return null;
    sum += minor;
  }
  return sum;
}

export const isEmpty = (line: Line) =>
  !line.debit.account && !line.credit.account && !line.amount.trim() && !line.memo.trim() &&
  !line.currency_amount.trim() && !line.quantity.trim();

/** The cells of a line's accounts that are sent: what a cell not shown holds is not. */
function extras(line: Line) {
  const currency = currencyCells(line) === "none" ? null : line.currency;
  return {
    currency: currency?.id ?? null,
    currency_amount: currency ? line.currency_amount : "",
    rate: currency ? line.rate : "",
    quantity: counts(line) ? line.quantity : "",
    invoice: namesInvoice(line) ? line.invoice : "",
  };
}

export function body(form: Form, date: string, memo: string, lines: Line[], action: "post" | "draft") {
  const side = (s: Side) => s.subconto.map((v) => v?.id ?? null);
  return {
    number: form.number,
    date,
    memo,
    action,
    lines: lines.filter((line) => !isEmpty(line)).map((line) => ({
      debit: line.debit.account?.id ?? null,
      debit_subconto: side(line.debit),
      credit: line.credit.account?.id ?? null,
      credit_subconto: side(line.credit),
      amount: line.amount,
      memo: line.memo,
      ...extras(line),
    })),
  };
}

/** The row of the form a line of the body is (counted from 1, as the server says): the empty
 * rows are not sent. null — not a row of this form. */
export function rowOfLine(lines: Line[], line: number | null): number | null {
  if (line === null) return null;
  return rowsSent(lines)[line - 1] ?? null;
}

/** The rows of the form the body sends, in order: the empty ones are not. */
export const rowsSent = (lines: Line[]) => lines.flatMap((l, row) => (isEmpty(l) ? [] : [row]));

/** Where the rules said the document goes wrong, in this form's rows. */
export type Mark = { row: number | null; cell: string | null; message: string };

export function markOf(lines: Line[], problem: { line: number | null; cell: string | null; message: string }): Mark {
  return { row: rowOfLine(lines, problem.line), cell: problem.cell, message: problem.message };
}

/** The line with what the last such posting had (`…/last`): the other side and the memo —
 * only where nothing is chosen or typed yet. null — nothing to add. */
export function withLastTime(line: Line, chosen: "debit" | "credit", other: Side, memo: string): Line | null {
  const to = chosen === "debit" ? "credit" : "debit";
  if (line[to].account !== null) return null;
  return { ...line, [to]: other, memo: line.memo.trim() ? line.memo : memo };
}

/** Pasted lines into the form at row `at` (the row being typed in; null — at the end): an
 * empty row there and the empty ones after it are filled first, the rest come after. */
export function pasteInto(lines: Line[], at: number | null, pasted: Line[]): Line[] {
  let from = at ?? lines.length;
  while (from > 0 && from === lines.length && isEmpty(lines[from - 1])) from -= 1; // the trailing empty row
  const result = [...lines];
  let row = from;
  for (const line of pasted) {
    while (row < result.length && !isEmpty(result[row])) row += 1;
    if (row < result.length) result[row] = line;
    else result.push(line);
    row += 1;
  }
  return result;
}
