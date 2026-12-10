/** The arithmetic of a line split into parts (D283), in kopeks: what is left
 * to lay out, and the part that takes the rest — a newcomer changes one amount, the
 * program does the subtraction. */
import { fromMinor, toMinor } from "../../shared/lib/money.ts";
import type { SplitPart } from "./splitApi.ts";

/** What is left of the bank's amount (minus — too much); null — an amount is not a number. */
export function left(parts: SplitPart[], total: string): number | null {
  let sum = 0;
  for (const p of parts) {
    const m = toMinor(p.amount);
    if (m === null) return null;
    sum += m;
  }
  return (toMinor(total) ?? 0) - sum;
}

/** After part `i` got its amount: the last part — a new part takes what is left (the same
 * account, its analytics); another one — the last part becomes the rest, when one is left. */
export function balanced(parts: SplitPart[], total: string, i: number): SplitPart[] {
  const rest = left(parts, total);
  if (rest === null || rest === 0) return parts;
  const last = parts.length - 1;
  if (i === last) {
    if (rest < 0) return parts;
    const from = parts[i];
    return [...parts, { account: from.account, analytics: from.analytics, invoice: "", amount: fromMinor(rest), memo: "" }];
  }
  const was = toMinor(parts[last].amount) ?? 0;
  if (was + rest <= 0) return parts;
  return parts.map((p, n) => (n === last ? { ...p, amount: fromMinor(was + rest) } : p));
}
