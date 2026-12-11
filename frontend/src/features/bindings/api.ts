/** «Коды привязки счетов» (`/api/c/<company>/bindings`, D294): a block a module, as the
 * server's sections give them — the page knows no module. */
import type { Answer } from "../../shared/api/answer.ts";
import { get, post } from "../../shared/api/http.ts";

/** `group` — the account above it: two accounts of one name are told apart by it. */
export type Account = { id: number; label: string; group?: string };
/** A rule: `key` — the block's own name of it; `account` — the company's; without it
 * `nothing` says what happens, and `state` whose the choice is: "set" — the company's,
 * "auto" — the program takes `nothing` by itself, "ask" — a load will ask. */
export type Row = {
  key: string; label: string; hint: string; nothing: string; account: Account | null;
  state: "set" | "auto" | "ask";
  without: "auto" | "ask"; // the state of the row when it has no account
};
export type Group = { title: string; hint: string; rows: Row[] };
/** `offer` — what is loaded already and stands elsewhere, to be moved (D298). */
export type Block = { section: string; title: string; groups: Group[]; offer: Offer | null };
export type BindingsPage = Answer & { blocks: Block[] };

/** What a block may offer: the loaded operations moved to where the rules say. */
export type Offer = { text: string; button: string; action: string };
export type Saved = { done: true; message: string; offer: Offer | null };

export const saveBlock = (company: string, section: string, rows: Record<string, number | null>, action?: string) =>
  post<Saved>(company, `bindings/${section}`, { rows, action });

/** Any account of the chart, by name (D276). */
export async function accounts(company: string, q: string, signal: AbortSignal): Promise<Account[]> {
  try {
    return (await get<{ items: Account[] }>(company, "choices", { what: "account", q }, signal)).items;
  } catch (e) {
    if (signal.aborted) throw e;
    return [];
  }
}
