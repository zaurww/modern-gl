/** «Курсы валют» as the server reads and takes them. */
import type { Answer } from "../../shared/api/answer.ts";
import { get, post } from "../../shared/api/http.ts";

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
