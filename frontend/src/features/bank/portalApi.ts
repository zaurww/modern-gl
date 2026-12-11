/** «ƏDV depozit с портала» (D272) as the server reads and takes it. */
import type { Answer } from "../../shared/api/answer.ts";
import { get, post } from "../../shared/api/http.ts";
import type { FileRow, Opening } from "./api.ts";

type Period = { from: string; to: string };

/** «ƏDV depozit с портала» (D272): what was loaded before, the period to load next. */
export type PortalPage = Answer & {
  account: { key: string; title: string };
  period: Period;
  loaded: string;
  again: boolean; // the period is loaded already
  start: boolean; // the account's page asked for this period: read the portal at once
  kept: boolean; // this period was read a moment ago and not loaded: shown as it was read
  changes: string[]; // changed since a reconciliation (D118)
};

type KindChoice = { kind: string; label: string };

/** A counterparty's new operations going one way: one decision (D290). */
export type ReviewGroup = {
  key: string;
  name: string;
  fullName: string;
  tin: string;
  direction: "in" | "out";
  in: string;
  out: string;
  kind: string | null; // a nature, or «#12» — the company's own kind (D282); null — several
  nature: string | null;
  account: string; // by name
  without: number; // the operations that name no e-qaimə
  doubt: string; // why to look at it; "" — nothing
  operations: string[]; // their references
};

/** The account's opening balance to take, and how the books agree with the portal then. */
export type PortalOpening = Opening & { balances: string; differs: boolean };

export type PortalAnswer = {
  groups?: ReviewGroup[]; // before loading
  kinds?: Record<"in" | "out" | "any", KindChoice[]>;
  opening?: PortalOpening | null; // after it
  rows: FileRow[];
  summary: string;
  balances: string;
  differs: boolean;
  loaded: string;
  changes: string[];
  canWrite: boolean;
  written?: boolean;
  reconciliation?: Reconciliation | null; // nothing left to load: how the period agrees (D118)
};
/** The period by the portal and the books: the words, the rows that differ; `marked` —
 * reconciled already with these figures. */
export type Reconciliation = {
  agreed: boolean; marked: boolean; words: string;
  rows: { day: string; who: string; amount: string; number: number | null; state: string }[];
};
/** The period the page showed marked reconciled with the portal. */
export const markReconciled = (company: string, key: string, period: { from: string; to: string }) =>
  post<{ done: true; message: string }>(company, `bank/${key}/portal/reconciled`, period);

/** `accounts`, `kinds`: what the user chose for a group (its key) — the GL account, the kind;
 * `confirmed` — the groups whose doubt the user answered (D290). */
export type PortalRequest = Period & { kept?: boolean; take?: string[] | null; post?: boolean; accounts?: Record<string, number>; kinds?: Record<string, string>; confirmed?: string[] };

/** The portal signed in (the program's window, minutes maybe — the server waits for it in a
 * request of its own); the company's VÖEN not known — is the portal's firm this company? */
export type SignedIn = { done?: true; ask?: string; askTin?: string };
/** A kind of the company's own (D282): -> its value in the portal's list, «#12». */
export const addKind = (company: string, body: { nature: string; name: string; account: number | null }) =>
  post<{ kind: string }>(company, "bank/types", body);

export const signInPortal = (company: string, key: string) =>
  post<SignedIn>(company, `bank/${key}/portal/signin`, {});

/** What loading the period would do (nothing written). */
export const checkPortal = (company: string, key: string, body: PortalRequest, signal: AbortSignal) =>
  post<PortalAnswer>(company, `bank/${key}/portal/check`, body, signal);

/** How far the reading of the portal got ("" — not reading): the page asks while it waits. */
export const portalProgress = (company: string, key: string) =>
  get<{ step: string }>(company, `bank/${key}/portal/progress`, {});

/** «Да»: the firm signed in on the portal is this company — its VÖEN remembered (D113). */
export const bindPortal = (company: string, key: string, tin: string) =>
  post<{ done: true }>(company, `bank/${key}/portal/tin`, { tin });

/** The operations ticked into the books. */
export const loadPortal = (company: string, key: string, body: PortalRequest) =>
  post<PortalAnswer>(company, `bank/${key}/portal`, body);
