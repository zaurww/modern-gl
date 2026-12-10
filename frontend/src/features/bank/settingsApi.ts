/** «Настройки банка» and «Курсы валют» as the server reads and takes them. */
import type { Answer } from "../../shared/api/answer.ts";
import { get, post } from "../../shared/api/http.ts";
import type { LineValue } from "./api.ts";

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
export async function lineAccountsAny(company: string, q: string, signal: AbortSignal): Promise<LineValue[]> {
  try {
    return (await get<{ items: LineValue[] }>(company, "choices", { what: "account", q }, signal)).items;
  } catch (e) {
    if (signal.aborted) throw e;
    return [];
  }
}

/** «Курсы валют»: the active currencies with the latest rate of each. */
export type RatesPage = Answer & {
  currencies: { id: number; code: string; name: string; rate: string; date: string; source: string }[];
  needed: number; // days an operation in a currency has no rate of its own for
  toLoad: number; // days of the page's period the Central Bank is to be asked for
  today: string;
};
/** The Central Bank's rates loaded: the days named, or those of a period that lack one. */
export const loadRates = (company: string, body: { days: string[] } | { from: string; to: string }) =>
  post<{ done: true; loaded: number; message: string }>(company, "bank/rates", body);
export const ratesProgress = (company: string) => get<{ step: string }>(company, "bank/rates/progress", {});
/** A rate typed by hand. */
export const setRate = (company: string, body: { currency: number; date: string; rate: string }) =>
  post<{ done: true; message: string }>(company, "bank/rates/set", body);
