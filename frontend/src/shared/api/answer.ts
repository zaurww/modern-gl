/** What every `/api/c/<company>/<page>` answer has: the page around the figures (D258). */
import type { Period } from "../lib/address.ts";

export type Pair = { debit: string; credit: string };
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
