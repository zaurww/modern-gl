/** «Зачесть авансы» (`web/bank/advances.py`, D78): the look at what would be offset, the offset. */
import { post } from "../../shared/api/http.ts";

export type AdvancePlan = {
  offsets: { account: string; amount: string; parts: { invoice: string; amount: string }[] }[];
  can: boolean; // there is something to offset
};
type Asked = { counterparty: number; date: string };

/** Each advance of the counterparty on the day against its unpaid e-qaimə (nothing written). */
export const checkAdvances = (company: string, asked: Asked, signal: AbortSignal) =>
  post<AdvancePlan>(company, "bank/advances/check", asked, signal);

export const offsetAdvances = (company: string, asked: Asked) =>
  post<{ message: string }>(company, "bank/advances", asked);
