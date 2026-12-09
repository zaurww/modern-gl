/** Which cells a line of the form has besides Дт, Кт, the sum and the memo — by what the
 * server says of its accounts: the currency cells, the quantity. Nothing is counted here. */
import type { Choice } from "../../shared/ui/Picker.tsx";
import type { Line, Side, ValueChoice } from "./entryModel.ts";

const ONLY = 1; // the account keeps every posting in a currency (52)
const EITHER = 2; // in manat or in a currency (60, 62)

/** "none" — a line in manat; "choose" — a currency may be chosen (60 with a foreign
 * partner); "all" — a line in a currency: the currency, the amount in it, the rate. */
export type CurrencyCells = "none" | "choose" | "all";

export function currencyCells(line: Line): CurrencyCells {
  const modes = [line.debit.account?.currency ?? 0, line.credit.account?.currency ?? 0];
  if (modes.includes(ONLY)) return "all";
  if (modes.includes(EITHER)) return line.currency ? "all" : "choose";
  return "none";
}

/** The line is on a counted account (01, 12…): it may say how many. */
export const counts = (line: Line) => Boolean(line.debit.account?.counted || line.credit.account?.counted);

/** The line is on a settlement or ƏDV account: it may name its e-qaimə. */
export const namesInvoice = (line: Line) => Boolean(line.debit.account?.invoice || line.credit.account?.invoice);

/** The side whose e-qaimə a payment pays (its counterparty's list): the debit's when it
 * names one, else the credit's. */
export const invoiceSide = (line: Line): "debit" | "credit" => (line.debit.account?.invoice ? "debit" : "credit");

/** A side chosen: an element with a currency of its own on a currency account (a USD bank
 * account) brings it to the line. */
export function currencyAfter(line: Line, side: Side): Choice | null {
  if (!side.account?.currency) return line.currency;
  const own = side.subconto.find((v): v is ValueChoice => Boolean(v?.currency))?.currency;
  return own ?? line.currency;
}

/** What the server counted for a line of a currency: the manat amount (none when typed)
 * and the rate, shown in grey in their cells. */
export type Counted = { amount: string | null; rate: string | null; invoice?: string } | null;

/** The counted values by row of the form: the server answers for the lines sent (the
 * empty rows are not). */
export function countedByRow(rowsSent: number[], counted: Counted[]): Map<number, Counted> {
  return new Map(rowsSent.map((row, n) => [row, counted[n] ?? null]));
}
