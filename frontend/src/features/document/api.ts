/** A document (`/api/c/<company>/doc/<n>`): its postings, a draft's form; the form's lists
 * and saving (D259). */
import { Problem, type Answer } from "../../shared/api/answer.ts";
import type { Form } from "./entryModel.ts";

export type Side = { account: string; subconto: string[] };
export type Posting = { debit: Side; credit: Side; amount: string; memo: string };

export type Document = Answer & {
  document: { number: number; date: string; memo: string; status: string; postings: Posting[] };
  form: Form | null; // a draft the entry form edits
};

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
