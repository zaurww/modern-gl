/** Addresses of the pages, as `web/layout.company_path` builds them. */
export type Period = { from: string; to: string; book: string };

export function companyPath(company: string, page: string, query?: Record<string, string>): string {
  const tail = query ? "?" + new URLSearchParams(query).toString() : "";
  return `/c/${encodeURIComponent(company)}/${page}${tail}`;
}

/** The company and the page of an address `/c/<name>/<page>[/<number>]`, or null. */
export function pageOf(path: string): { company: string; page: string; rest: string[] } | null {
  const parts = path.split("/").filter(Boolean);
  if (parts.length < 3 || parts[0] !== "c") return null;
  return { company: decodeURIComponent(parts[1]), page: parts[2], rest: parts.slice(3) };
}

export function yearOf(period: Period, step: number): Period {
  const year = Number(period.from.slice(0, 4)) + step;
  return { from: `${year}-01-01`, to: `${year}-12-31`, book: period.book };
}
