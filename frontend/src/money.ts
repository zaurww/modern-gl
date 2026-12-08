/** Amounts typed into the form, in minor units (kopeks) — integers, never floats. */

/** "1 200,5" → 120050; "" → 0; anything else → null (the form shows it, the server says why). */
export function toMinor(text: string): number | null {
  const clean = text.replace(/[\s ]/g, "").replace(",", ".");
  if (!clean) return 0;
  const match = /^(-?)(\d+)(?:\.(\d{0,2}))?$/.exec(clean);
  if (!match) return null;
  const minor = Number(match[2]) * 100 + Number((match[3] ?? "").padEnd(2, "0"));
  return match[1] ? -minor : minor;
}

/** 120050 → "1200.50": the form of `answers` that `amount()` shows. */
export function fromMinor(minor: number): string {
  const sign = minor < 0 ? "-" : "";
  const abs = Math.abs(minor);
  return `${sign}${Math.trunc(abs / 100)}.${String(abs % 100).padStart(2, "0")}`;
}
