/** "1234.50" as a report shows it: «1 234.50», a minus in brackets, a zero empty (D127).
 * Works on the string, as `web/layout.amount`: the amount stays exact. */
export function amount(text: string): string {
  const negative = text.startsWith("-");
  const [whole, cents = ""] = text.replace(/^-/, "").split(".");
  if (!/[1-9]/.test(whole + cents)) return "";
  const groups = whole.replace(/\B(?=(\d{3})+$)/g, " ");
  const shown = cents ? `${groups}.${cents}` : groups;
  return negative ? `(${shown})` : shown;
}
