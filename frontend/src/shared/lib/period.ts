/** The period of the window (D105), as the program's `domain/period_input`: whole months,
 * quarters and years by their names, ‹ › — the same kind of period before or after. */
export type Span = { from: string; to: string };
/** A usual period of the window, one click (the server's `web/shared/periods`). */
export type Preset = { caption: string; from: string; to: string };
/** The months: short in the window's grid, long in the field. */
export type Calendar = { months: string[]; monthsShort: string[] };

const iso = (d: Date) =>
  `${d.getUTCFullYear()}-${String(d.getUTCMonth() + 1).padStart(2, "0")}-${String(d.getUTCDate()).padStart(2, "0")}`;
const parse = (s: string) => new Date(`${s}T00:00:00Z`);

export function monthBounds(year: number, month: number): Span {
  return { from: iso(new Date(Date.UTC(year, month - 1, 1))), to: iso(new Date(Date.UTC(year, month, 0))) };
}

export function quarterBounds(year: number, quarter: number): Span {
  return { from: monthBounds(year, quarter * 3 - 2).from, to: monthBounds(year, quarter * 3).to };
}

/** How many whole calendar months the period is; 0 — not whole months. */
export function monthsLong(p: Span): number {
  const a = parse(p.from);
  const b = parse(p.to);
  if (a.getUTCDate() !== 1 || p.to !== monthBounds(b.getUTCFullYear(), b.getUTCMonth() + 1).to) return 0;
  return (b.getUTCFullYear() - a.getUTCFullYear()) * 12 + b.getUTCMonth() - a.getUTCMonth() + 1;
}

const short = (s: string) => `${s.slice(8, 10)}.${s.slice(5, 7)}`;
const full = (s: string) => `${short(s)}.${s.slice(0, 4)}`;

/** «Oktyabr 2026», «3 rüb 2026», «2026», «05.10.2026», «01.10 — 15.10.2026». */
export function describe(p: Span, months: string[], quarterLong: string): string {
  const year = Number(p.from.slice(0, 4));
  const month = Number(p.from.slice(5, 7));
  const long = monthsLong(p);
  if (long === 1) return `${months[month - 1]} ${year}`;
  if (long === 3 && month % 3 === 1) {
    return quarterLong.replace("{n}", String((month + 2) / 3)).replace("{year}", String(year));
  }
  if (long === 12 && month === 1) return String(year);
  if (p.from === p.to) return full(p.from);
  return `${p.from.slice(0, 4) === p.to.slice(0, 4) ? short(p.from) : full(p.from)} — ${full(p.to)}`;
}

/** ‹ ›: a month by a month, a quarter by a quarter, a year by a year; any other period by
 * its own length in days. */
export function shift(p: Span, steps: number): Span {
  const long = monthsLong(p);
  if (long) {
    const start = Number(p.from.slice(0, 4)) * 12 + Number(p.from.slice(5, 7)) - 1 + steps * long;
    const end = start + long - 1;
    return {
      from: monthBounds(Math.floor(start / 12), (start % 12) + 1).from,
      to: monthBounds(Math.floor(end / 12), (end % 12) + 1).to,
    };
  }
  const days = (parse(p.to).getTime() - parse(p.from).getTime()) / 86400000 + 1;
  const move = (s: string) => iso(new Date(parse(s).getTime() + steps * days * 86400000));
  return { from: move(p.from), to: move(p.to) };
}
