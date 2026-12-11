/** The marked lines of a statement (`web/bank/marked.py`, D256, D243): the search, the
 * marked changed at once or deleted, a deleted line restored. */
import { get, post } from "../../shared/api/http.ts";
import type { LineValue } from "./api.ts";

/** What the search leaves: the documents' numbers, the removed lines, their sum in words. */
export type Found = { numbers: number[]; removals: number[]; summary: string };

export const findLines = (company: string, key: string, query: { from: string; to: string; q: string }, signal: AbortSignal) =>
  get<Found>(company, `bank/${key}/found`, query, signal);

export type Directories = {
  directories: { kind: number; name: string }[];
  owner: number | null;
  accounts: { id: number; label: string }[]; // the accounts the lines are on, the most used first
};

/** The directories the marked lines' accounts keep; `owner` — whose contracts are offered. */
export const markedDirectories = (company: string, key: string, numbers: number[]) =>
  get<Directories>(company, `bank/${key}/directories`, { numbers: numbers.join(",") });

/** The elements of a directory (a contract — of `owner`); one that does not answer — none. */
export async function directoryValues(company: string, kind: number, owner: number | null, q: string, signal: AbortSignal) {
  const query = { what: "value", kind: String(kind), q, ...(owner === null ? {} : { owner: String(owner) }) };
  try {
    return (await get<{ items: LineValue[] }>(company, "choices", query, signal)).items;
  } catch (e) {
    if (signal.aborted) throw e;
    return [];
  }
}

export type MarkedChange =
  | { action: "counterparty" | "value"; value: number }
  | { action: "kind"; value: string }
  | { action: "account"; value: [number, number] } // the lines on one account go to another
  | { action: "line-account"; value: number } // a draft's own line: its account
  | { action: "move"; value: string } // to another bank account, by its key
  | { action: "post" | "unpost" | "checked" | "remove" | "duplicates" }
  | { action: "not-this"; removals: number[] }; // the crossed-out lines go too

/** The marked operations changed, posted, moved or deleted; `undo` — the token of «Geri al». */
export const changeMarked = (company: string, key: string, numbers: number[], change: MarkedChange) =>
  post<{ message: string; undo?: string }>(company, `bank/${key}/marked`, { ...change, numbers });

export const undoRemoval = (company: string, key: string, token: string) =>
  post<{ message: string }>(company, `bank/${key}/undo`, { token });

/** The deleted lines restored, said duplicates, or money missing again. */
export const changeRemoved = (company: string, key: string, removals: number[], action: "restore" | "duplicate" | "missing") =>
  post<{ message: string }>(company, `bank/${key}/removed`, { action, removals });
