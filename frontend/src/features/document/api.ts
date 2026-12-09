/** A document (`/api/c/<company>/doc/<n>`): its postings, a draft's form; the form's lists
 * and saving (D259). */
import type { Answer } from "../../shared/api/answer.ts";
import { get, post } from "../../shared/api/http.ts";
import type { Form, Side as FormSide } from "./entryModel.ts";
import type { Counted } from "./lineCells.ts";

export type Side = { account: string; subconto: string[] };
export type Posting = { debit: Side; credit: Side; amount: string; memo: string };

export type Document = Answer & {
  document: { number: number; date: string; memo: string; status: string; postings: Posting[] };
  form: Form | null; // a draft the entry form edits
  actions: { copy: boolean; unpost: boolean; delete: boolean }; // what «⋯» offers
};

/** «Отменить проведение» or «Удалить», with the reason told (one `Ledger` scenario). */
export const changeDocument = (company: string, what: "unpost" | "delete", number: number, reason: string) =>
  post<{ done: true }>(company, `doc/${what}`, { number, reason });

/** What a cell of the entry form offers for the text typed (`/api/c/<company>/choices`). */
export async function choices<T>(company: string, query: Record<string, string>, signal: AbortSignal): Promise<T[]> {
  try {
    return (await get<{ items: T[] }>(company, "choices", query, signal)).items;
  } catch (e) {
    if (signal.aborted) throw e;
    return []; // a list that does not answer offers nothing; the cell keeps what was typed
  }
}

/** A name typed in a subconto cell, added to its directory — or the counterparty entered
 * already under another spelling (`…/value`); null — refused (the cell keeps the text). */
export async function newValue<T>(company: string, kind: number, name: string, owner: number | null): Promise<T | null> {
  try {
    return await post<T>(company, "value", { kind, name, owner });
  } catch {
    return null;
  }
}

/** An e-qaimə of the line's counterparty still to pay (`choices?what=invoice`). */
export type InvoiceChoice = { id: number; label: string; owed?: string; date?: string };

/** The form sent: the document's number, or why it was not saved. */
export async function saveDocument(company: string, body: object): Promise<number> {
  return (await post<{ number: number }>(company, "doc", body)).number;
}

/** A posting the form would make (F7): the account's code and name, the subconto's names. */
export type PreviewSide = { account: string; name: string; subconto: string[] };
export type PreviewPosting = { debit: PreviewSide; credit: PreviewSide; amount: string; memo: string };

/** Would the form post (`…/doc/check`: posting run and rolled back on the server). */
export type Check = { lines: Counted[] } & (
  | { ok: true; postings: PreviewPosting[] }
  | { ok: false; problem: string; line: number | null; cell: string | null }
);

export const checkDocument = (company: string, body: object, signal: AbortSignal) =>
  post<Check>(company, "doc/check", body, signal);

/** «As the last time»: the other side and the memo of the latest posting with this side. */
export type LastTime = { found: false } | { found: true; other: FormSide; memo: string };

export const lastTime = (company: string, side: "debit" | "credit", account: number, subconto: (number | null)[]) =>
  get<LastTime>(company, "last", { side, account: String(account), subconto: JSON.stringify(subconto) });

/** Lines pasted from Excel, read on the server (`…/doc/paste`): as the form keeps them. */
export type Pasted = { lines: Form["lines"]; errors: string[] };

export const readPasted = (company: string, text: string) => post<Pasted>(company, "doc/paste", { text });
