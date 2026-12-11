/** Operations from outside — the tax portal, a bank's file — looked through by counterparty
 * before they are loaded (D290): what the server says of them. Whose they are, the page that
 * shows them knows; `Review` does not. */
import { post } from "../../shared/api/http.ts";
import type { FileRow } from "./api.ts";

type KindChoice = { kind: string; label: string };

/** A counterparty's new operations going one way: one decision (D290). */
export type ReviewGroup = {
  key: string;
  name: string;
  fullName: string;
  tin: string;
  folder?: string; // the folder of the directory the counterparty is in (D297)
  direction: "in" | "out";
  in: string;
  out: string;
  kind: string | null; // a nature, or «#12» — the company's own kind (D282); null — several
  fixed?: boolean; // a transfer, a conversion: the accounts say what it is — nothing to choose
  nature: string | null;
  account: string; // by name
  without: number; // the operations that name no e-qaimə
  doubt: string; // why to look at it; "" — nothing
  operations: string[]; // their references
};

/** What `Review` shows: the operations, and before loading — their groups and the kinds a
 * group may be given, by the way its money goes (`any` — the marked go both ways). */
export type Reviewed = {
  groups?: ReviewGroup[];
  kinds?: Record<"in" | "out" | "any", KindChoice[]>;
  rows: FileRow[];
  folders?: Folder[]; // the folders a counterparty may be put into
};

/** A folder of the counterparties' directory (D297): its settlement account is a rule. */
export type Folder = { id: number; name: string };
export type Party = { tin: string; name: string };

/** The counterparties put into a folder: its id, or the name of a new one. */
export const setFolder = (company: string, parties: Party[], group: number | string) =>
  post<{ done: true; message: string; moved: number; folders: Folder[] }>(company, "bank/folder", { parties, group });
