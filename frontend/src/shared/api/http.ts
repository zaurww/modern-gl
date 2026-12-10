/** The one way to the server: JSON in and out, an error as `Problem` with the server's words
 * and, when the rules said where, the line and the cell of a form. Only `shared/api` calls
 * `fetch` (tests/test_frontend_architecture.py). */
import type { Labels } from "./answer.ts";

export class Problem extends Error {
  constructor(
    message: string,
    readonly labels: Labels,
    readonly line: number | null = null, // where in a form (counted from 1), when said
    readonly cell: string | null = null,
  ) {
    super(message);
  }
}

const apiPath = (company: string, path: string, query?: Record<string, string>) =>
  `/api/c/${encodeURIComponent(company)}/${path}${query ? "?" + new URLSearchParams(query) : ""}`;

async function answer<T>(response: Response): Promise<T> {
  const data = await response.json().catch(() => ({ error: response.statusText }));
  if (!response.ok) throw new Problem(data.error, data.labels ?? {}, data.line ?? null, data.cell ?? null);
  return data as T;
}

/** GET `/api<path><search>`: the figures of a page by its own address. */
export async function getPage<T>(path: string, search: string, signal?: AbortSignal): Promise<T> {
  return answer<T>(await fetch(`/api${path}${search}`, { signal }));
}

/** POST JSON to `/api<path>`: a page of no company (a new company). */
export async function postPage<T>(path: string, body: object): Promise<T> {
  return answer<T>(await fetch(`/api${path}`, {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify(body),
  }));
}

/** GET `/api/c/<company>/<path>?<query>`. */
export async function get<T>(company: string, path: string, query: Record<string, string>, signal?: AbortSignal): Promise<T> {
  return answer<T>(await fetch(apiPath(company, path, query), { signal }));
}

/** POST JSON to `/api/c/<company>/<path>` (the server takes only its own pages' JSON). */
export async function post<T>(company: string, path: string, body: object, signal?: AbortSignal): Promise<T> {
  return answer<T>(await fetch(apiPath(company, path), {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify(body),
    signal,
  }));
}
