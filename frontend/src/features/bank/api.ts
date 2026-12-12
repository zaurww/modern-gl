/** «Банк» as the server reads it (`web/bank.py`): accounts by group, the statements of one,
 * a statement with its lines. Amounts are text in the account's currency ("1200.50"). */
import type { Answer } from "../../shared/api/answer.ts";
import { get, post } from "../../shared/api/http.ts";
import type { Reviewed } from "./reviewApi.ts";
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
  status: "open" | "ok" | "diff" | "waits"; // waits — differs only by the drafts not posted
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
  account: Place; statements: BankStatement[]; total: { in: string; out: string; lines: number; drafts: number };
  waiting: string; // the drafts not posted, said once over the list; "" — none
  lacking: string; // those of them that name an e-qaimə the books lack (D300); "" — none
  came: string; // those whose e-qaimə are in the books by now: to check again; "" — none
  causes: { cause: string; n: number }[]; // why the drafts of the period wait, how many of each
  opening?: Opening | null; details?: AccountDetails | null;
};
/** The drafts checked again: what the e-qaimə loaded since answer is posted (D300). */
export const recheckWaiting = (company: string, key: string) => post<{ message: string }>(company, `bank/${key}/recheck`, {});
/** «That IBAN is no bank account of ours — it is this GL account»: its lines go there (D303). */
/** «The purpose has these words — the account is that» (D305): the rule and its lines. */
export const answerText = (company: string, key: string, words: string, account: number, value: number | null) =>
  post<{ message: string }>(company, `bank/${key}/text`, { words, account, value });
export const answerIban = (company: string, key: string, iban: string, account: number) =>
  post<{ message: string }>(company, `bank/${key}/iban`, { iban, account });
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
  kind: string; // what the operation is, in words; "" — not a bank operation
  // a draft's kind as its list has it (a nature, «#12» — the company's own): chosen on the
  // line as when it was loaded; null — nothing to choose
  choice: string | null;
  direction: "in" | "out" | "";
  cause?: string | null; // why a draft waits (`labels["cause.…"]`); null — not a draft
  account: string; // the other side's accounts by name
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
  kinds?: Reviewed["kinds"]; // what a draft's line may be, by the way of its money (D293)
  // what to do about a cause of waiting, said over its lines; `ibans` — the accounts
  // transfers wait for, each to be answered once (D303)
  hints?: Record<string, { text: string; ibans?: { iban: string; n: number }[]; words?: boolean }>;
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
  // the ƏDV deposit's line apart (D282): its kind, the account by name, e-qaimə
  kind?: string | null; // a nature, or «#12» — the company's own kind (D282)
  nature?: string | null;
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

export type FilesAnswer = Pick<Reviewed, "groups" | "kinds"> & {
  files: FileAccount[];
  listKey?: string; // a bank account the list of GL accounts is asked by; "" — none yet
  newAccount?: NewAccountForm; // for the company's own account a line lacks
  errors: string[]; // the files not read
  rows: FileRow[];
  summary: string;
  notes: string[]; // no rate of the Central Bank, e-qaimə not loaded
  rateDays?: string[]; // the days a currency of the files has no rate of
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
  // what the person said of the lines by counterparty (D293): by the group's key
  kinds?: Record<string, string>;
  accounts?: Record<string, number>;
  confirmed?: string[];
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

/** «Удалить загруженное за период»: the bank's and the portal's lines of the period go;
 * the server's words say how many. */
export const removeLoaded = (company: string, key: string, period: { from: string; to: string }) =>
  post<{ message: string; opening: Opening | null }>(company, `bank/${key}/remove-loaded`, period);

/** The account's opening balance taken back (D290). */
export const removeOpening = (company: string, key: string) =>
  post<{ message: string }>(company, `bank/${key}/opening/remove`, {});
