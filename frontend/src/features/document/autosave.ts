/** Nothing typed is lost (D-new2): the form keeps what it holds in the browser's storage
 * until it is saved; opened again — the same document as the server had it then — it comes
 * back. The server's document changed since: the kept typing is not put over it. */
import type { Draft } from "./entryModel.ts";

type Kept = { base: string; draft: Draft };

export const keyOf = (company: string, number: number | null) =>
  `modern-gl:entry:${company}:${number ?? "new"}`;

/** The kept draft, when it was typed over the same server document (`base`). */
export function restored(kept: string | null, base: string): Draft | null {
  if (!kept) return null;
  try {
    const found = JSON.parse(kept) as Kept;
    return found.base === base && found.draft ? found.draft : null;
  } catch {
    return null; // not ours or broken: nothing comes back
  }
}

export const kept = (base: string, draft: Draft) => JSON.stringify({ base, draft } satisfies Kept);

/** The browser's storage; a browser without it (private mode) keeps nothing, says nothing. */
export const storage = {
  read(key: string): string | null {
    try {
      return localStorage.getItem(key);
    } catch {
      return null;
    }
  },
  write(key: string, value: string | null) {
    try {
      if (value === null) localStorage.removeItem(key);
      else localStorage.setItem(key, value);
    } catch {
      // full or forbidden: the form works on, unkept
    }
  },
};
