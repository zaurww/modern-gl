/** The document the form edits (D259, a trial): its lines as the cells hold them, and the
 * body `POST /api/c/<company>/doc` takes. Nothing about accounting is decided here. */
import { toMinor } from "../../shared/lib/money.ts";
import type { Choice } from "../../shared/ui/Picker.tsx";

export type { Choice };
export type Position = { pos: number; kind: number; name: string; owner: number | null };
export type AccountChoice = Choice & { short: string; subconto: Position[] };
export type Side = { account: AccountChoice | null; subconto: (Choice | null)[] };
export type Line = { debit: Side; credit: Side; amount: string; memo: string };

/** What the server gives the form: a new document (number null) or a draft's lines. */
export type Form = {
  number: number | null;
  date: string;
  memo: string;
  lines: { debit: Side; credit: Side; amount: string; memo: string }[];
};

/** What the form holds and Ctrl+Z steps through: the head and the lines. */
export type Draft = { date: string; memo: string; lines: Line[] };

export const draftOf = (form: Form): Draft => ({
  date: form.date,
  memo: form.memo,
  lines: form.lines.length ? form.lines : [emptyLine()],
});

export const emptySide = (): Side => ({ account: null, subconto: [null, null, null] });
export const emptyLine = (): Line => ({ debit: emptySide(), credit: emptySide(), amount: "", memo: "" });

/** The side with another account: its elements go — they belong to the old one's kinds. */
export const withAccount = (account: AccountChoice | null): Side => ({ account, subconto: [null, null, null] });

/** The element the owner position holds: a contract list shows its counterparty's. */
export function ownerOf(side: Side, position: Position): number | null {
  return position.owner === null ? null : side.subconto[position.owner]?.id ?? null;
}

export function total(lines: Line[]): number | null {
  let sum = 0;
  for (const line of lines) {
    const minor = toMinor(line.amount);
    if (minor === null) return null;
    sum += minor;
  }
  return sum;
}

export const isEmpty = (line: Line) => !line.debit.account && !line.credit.account && !line.amount.trim() && !line.memo.trim();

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
    })),
  };
}

/** The row of the form a line of the body is (counted from 1, as the server says): the empty
 * rows are not sent. null — not a row of this form. */
export function rowOfLine(lines: Line[], line: number | null): number | null {
  if (line === null) return null;
  const kept = lines.flatMap((l, row) => (isEmpty(l) ? [] : [row]));
  return kept[line - 1] ?? null;
}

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
