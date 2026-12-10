/** «Банк» as the server reads it (`web/bank.py`): accounts by group, the statements of one,
 * a statement with its lines. Amounts are text in the account's currency ("1200.50"). */
import type { Answer } from "../../shared/api/answer.ts";
import { get, post } from "../../shared/api/http.ts";
import type { LineParts, SentPart, SplitPart } from "./splitApi.ts";

export type Tone = "green" | "amber" | "red" | null;

export type BankAccount = {
  key: string; // "21-41": the GL account and the element of the bank account directory
  title: string;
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

/** What the form of a new account offers (only with `--write`). */
export type NewAccountForm = {
  kinds: { kind: string; title: string; hint: string }[];
  currencies: { id: number; code: string }[];
  byIban?: Record<string, string>; // the currency an IBAN names (its code) -> its id
};

export type BankAccounts = Answer & {
  groups: { kind: string; name: string; accounts: BankAccount[] }[];
  newAccount?: NewAccountForm;
};

export type NewAccount = { kind: string; iban: string; currency: string; name: string; digits: string };

/** A new bank account: the GL account follows its kind (the server decides); its key. */
export const addAccount = (company: string, body: NewAccount) =>
  post<{ key: string }>(company, "bank/new", body);

export type Place = { key: string; title: string; currency: string; cash: boolean; deposit: boolean };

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

/** The opening balance the first statement offers: what the page says, its button. */
export type Opening = { text: string; button: string };

export const takeOpening = (company: string, key: string) =>
  post<{ document: number }>(company, `bank/${key}/opening`, {});

/** The bank's balance at the end of a statement; "" — taken back (not entered). */
export const setClosing = (company: string, key: string, body: { from: string; to: string; amount: string }) =>
  post<{ done: true }>(company, `bank/${key}/closing`, body);

/** What the form of an account's details starts with; `iban` null — the ƏDV deposit has none. */
export type AccountDetails = { name: string; iban: string | null; card: boolean; digits: string; closed: boolean };
export type BankStatements = Answer & {
  account: Place; statements: BankStatement[]; opening?: Opening | null; details?: AccountDetails | null;
};
export const setDetails = (company: string, key: string, body: AccountDetails) =>
  post<{ done: true }>(company, `bank/${key}/details`, body);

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
  operation: boolean; // a bank operation: it can be marked and changed with the others (D256)
  removal: number | null; // a deleted line of the bank, by its removal (D243)
  // a draft's answers: the button that posts it as it is («Аванс — провести»), and whether
  // an e-qaimə can be chosen; null — not a draft, or the page only reads
  answer: { post: string; invoices: boolean } | null;
};

type Period = { from: string; to: string };

export type OneStatement = Answer & {
  account: Place;
  opening?: Opening | null;
  entry?: { counterpartyKind: number | null; counterpartyName: string }; // a line can be typed
  // what the marked can be given: the kinds; the other accounts of the currency — to move to
  marked?: { kinds: { kind: string; label: string }[]; targets: { key: string; title: string }[] };
  before: Period | null; // the statement before it (Alt+←), null — none
  after: Period | null;
  statement: Partial<BankStatement> & { from: string; to: string; opening: string; closing: string; lines: StatementLine[] };
};

/** A statement file sent: its name and bytes in base64 (the browser keeps them between steps). */
export type SentFile = { name: string; data: string };

export type FileAccount = {
  iban: string;
  name: string; // the file's name
  about: string; // "Kapital Bank · AZ… · AZN · 01.08–05.08.2026"
  choices: { key: string; label: string }[]; // "new" — the account the file brings
  none: string; // said when there is nothing to choose
  chosen: string | null;
};

export type FileRow = {
  reference: string;
  ticked: boolean | null; // null — nothing to tick: in the books already, or written
  date: string;
  name: string; // short («BETA MMC»)
  fullName?: string; // as the bank or the portal writes it
  tin: string;
  in: string;
  out: string;
  becomes: string;
  party: string | null; // whose account may be chosen (`accounts` of the request); null — not now
  ownIban?: string; // the company's own account the transfer needs, not made yet
  ownCurrency?: string; // its currency as the IBAN says; "" — not said
  // the ƏDV deposit's line apart (D282): its kind, the kinds of its way, the account by name, e-qaimə
  kind?: string | null; // a nature, or «#12» — the company's own kind (D282)
  nature?: string | null;
  kinds?: { kind: string; label: string }[];
  account?: string;
  invoices?: string;
  state: string;
  tone: "amber" | "red" | "muted" | null;
  number: number | null; // its document, once written
  // a new line (D283): the operation it becomes — its bank account and parts; split by the user;
  // the split offered (several unpaid e-qaimə come to its amount exactly)
  split?: Omit<LineParts, "number"> & { key: string };
  splitBy?: boolean;
  offer?: { text: string; parts: SplitPart[] };
};

export type FilesAnswer = {
  files: FileAccount[];
  newAccount?: NewAccountForm; // for the company's own account a line lacks
  errors: string[]; // the files not read
  rows: FileRow[];
  summary: string;
  notes: string[]; // no rate of the Central Bank, e-qaimə not loaded
  balances: string;
  differs: boolean;
  canWrite: boolean;
  written?: boolean;
  account?: string | null; // written: the one account the files went to — «Готово» opens it
};

export type FilesRequest = {
  files: SentFile[];
  account?: string; // the account the page was opened from
  places?: Record<string, string> | null; // IBAN -> account key; null — the program's choice
  take?: string[] | null; // the references ticked; null — all
  post?: boolean;
  splits?: Record<string, SentPart[]>; // the lines split by the user, by reference (D283)
};

/** What loading the files would do (nothing written). */
export const checkFiles = (company: string, body: FilesRequest, signal: AbortSignal) =>
  post<FilesAnswer>(company, "bank/file/check", body, signal);

/** The lines ticked into the books: posted when sure (`post`), or all drafts. */
export const loadFiles = (company: string, body: FilesRequest) => post<FilesAnswer>(company, "bank/file", body);

/** An account the typed line offers (`web/bank_entry.py`): `id` — the account, or minus
 * the bank account of a transfer; what it brings — the analytics cell, e-qaimə. */
export type LineAccount = {
  id: number;
  account: number;
  bank: number | null;
  label: string; // the name, not the number (D276)
  group: string; // the group it is in, in grey
  analytics: { kind: number; name: string; optional: boolean } | null;
  invoice: boolean;
  direction: "in" | "out"; // the way money usually goes on it
};
export type LineValue = { id: number; label: string };
export type LineInvoice = { id: number; label: string; date: string; amount: string };

type Items<T> = { items: T[] };

/** The list a cell of the line offers; one that does not answer offers nothing. */
async function listed<T>(request: Promise<Items<T>>, signal: AbortSignal): Promise<T[]> {
  try {
    return (await request).items;
  } catch (e) {
    if (signal.aborted) throw e;
    return [];
  }
}

export const lineAccounts = (company: string, key: string, q: string, signal: AbortSignal) =>
  listed(get<Items<LineAccount>>(company, `bank/${key}/accounts`, { q }, signal), signal);

export const lineValues = (company: string, kind: number, q: string, signal: AbortSignal) =>
  listed(get<Items<LineValue>>(company, "choices", { what: "value", kind: String(kind), q }, signal), signal);

export const lineInvoices = (company: string, key: string, query: Record<string, string>, signal: AbortSignal) =>
  listed(get<Items<LineInvoice>>(company, `bank/${key}/invoices`, query, signal), signal);

/** The account and analytics of the counterparty's money last time; null — none. */
export async function lastTime(company: string, key: string, counterparty: number) {
  try {
    const answer = await get<{ last: { account: LineAccount; analytics: LineValue | null } | null }>(
      company, `bank/${key}/last`, { counterparty: String(counterparty) });
    return answer.last;
  } catch {
    return null;
  }
}

/** A name the directory lacks, added (or the one entered already); null — refused. */
export async function newCounterparty(company: string, kind: number, name: string): Promise<LineValue | null> {
  try {
    return await post<LineValue>(company, "value", { kind, name, owner: null });
  } catch {
    return null;
  }
}

export type TypedLine = {
  date: string; from: string; to: string;
  counterparty: number | null; account: number | null; bank: number | null; analytics: number | null;
  invoice: string; in: string; out: string; memo: string;
};

/** The line posted as a bank operation (one `Ledger` scenario); a refusal — `Problem`. */
export const postLine = (company: string, key: string, line: TypedLine) =>
  post<{ done: true }>(company, `bank/${key}/line`, line);

/** A statement's line as it is, to correct it (F2): `byBank` — the bank said the amount;
 * `parts` — how many parts it has; `party` — its kind names a counterparty. */
export type LineFact = {
  number: number; date: string; direction: "in" | "out"; amount: string; memo: string;
  counterparty: LineValue | null; byBank: boolean; parts: number; party: boolean;
};
export const lineFact = (company: string, key: string, number: number) =>
  get<LineFact>(company, `bank/${key}/fact`, { number: String(number) });

/** The line corrected; `message` — it left the statement shown, and to which day. */
export const changeLine = (company: string, key: string, body: {
  number: number; date: string; memo: string; counterparty: number | null; amount: string; from: string; to: string;
}) => post<{ done: true; message: string }>(company, `bank/${key}/change`, body);

/** «Настройки банка»: the accounts of the roles and of the company's own kinds. */
export type BankSettingsPage = Answer & {
  roles: { role: string; label: string; nothing: string; hint: string; account: LineValue | null }[];
  kinds: { id: number; label: string; account: LineValue | null }[];
  feesElsewhere: number; // fees of the open period that are not on the fee account
};
export const saveSettings = (company: string, body: {
  roles: Record<string, number | null>; kinds: Record<string, number | null>; moveFees: boolean;
}) => post<{ done: true; message: string; feesElsewhere: number }>(company, "bank/settings", body);

/** Any account of the chart, by name (D276): what a setting may be. */
export const lineAccountsAny = (company: string, q: string, signal: AbortSignal) =>
  listed(get<Items<LineValue>>(company, "choices", { what: "account", q }, signal), signal);

/** «ƏDV depozit с портала» (D272): what was loaded before, the period to load next. */
export type PortalPage = Answer & {
  account: { key: string; title: string };
  period: Period;
  loaded: string;
  again: boolean; // the period is loaded already
  changes: string[]; // changed since a reconciliation (D118)
};

export type PortalAnswer = {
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

/** `accounts`: the account the user chose for a counterparty (its `party`) — the GL account. */
export type PortalRequest = Period & { take?: string[] | null; post?: boolean; accounts?: Record<string, number>; kinds?: Record<string, string> };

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

/** «Удалить загруженное за период»: the bank's and the portal's lines of the period go;
 * the server's words say how many. */
export const removeLoaded = (company: string, key: string, period: { from: string; to: string }) =>
  post<{ message: string }>(company, `bank/${key}/remove-loaded`, period);
