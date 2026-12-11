/** What a statement's page does with its marked lines (D256, D243): the ticks, the search,
 * what was said last (with «Geri al» after a deletion) and the actions — each one request,
 * all the marked or none; then the page reads the statement again. */
import { useEffect, useState } from "react";
import { Problem } from "../../shared/api/http.ts";
import { useTicks, type Ticks } from "../../shared/ui/Tick.tsx";
import type { OneStatement, StatementLine } from "./api.ts";
import { changeMarked, changeRemoved, findLines, undoRemoval, type Found, type MarkedChange } from "./markedApi.ts";

/** A line's key among the ticks: its document, or its removal; null — not to be marked. */
export const lineKey = (x: StatementLine) =>
  x.removal !== null ? `r${x.removal}` : x.operation && x.number !== null ? `n${x.number}` : null;

export type Said = { text: string; bad?: boolean; undo?: string };

export type Marked = {
  ticks: Ticks;
  shown: StatementLine[]; // the lines the search leaves
  query: string;
  search: (text: string) => void;
  found: Found | null; // null — not searching
  only: string | null; // the one cause of waiting shown (`?only=`); null — every line
  showAll: () => void;
  numbers: number[]; // the documents of the ticked operations
  removals: number[]; // the ticked deleted lines
  said: Said | null;
  change: (change: MarkedChange) => Promise<void>; // throws `Problem`: the panel says it
  run: (action: "post" | "unpost" | "checked" | "remove" | "duplicates" | "not-this") => void; // at once, no question
  removed: (action: "restore" | "duplicate" | "missing", removals?: number[]) => void;
  undo: () => void;
  post: (number: number) => void; // a draft answered on its line: posted as it is
  answer: (number: number, change: MarkedChange) => void; // its kind or account said on the line
  done: (answer: { message: string; undo?: string }) => void; // said, the statement read again
  failed: (e: unknown) => void; // why not, said in red
};

export function useMarked(data: OneStatement, reload: () => void): Marked {
  const { company, statement: s } = data;
  const key = data.account.key;
  const [query, setQuery] = useState("");
  const [found, setFound] = useState<Found | null>(null);
  const [said, setSaid] = useState<Said | null>(null);
  // the list of statements sent here for one cause: only the drafts that wait for it
  const [only, setOnly] = useState(() => new URLSearchParams(location.search).get("only"));
  useEffect(() => {
    if (!query.trim()) return setFound(null);
    const request = new AbortController();
    const wait = setTimeout(() => {
      findLines(company, key, { from: s.from, to: s.to, q: query }, request.signal).then(setFound, () => undefined);
    }, 150);
    return () => {
      clearTimeout(wait);
      request.abort();
    };
  }, [query, s.lines]); // the statement read again: found again
  const isFound = (x: StatementLine) =>
    found === null || (x.removal !== null ? found.removals.includes(x.removal) : found.numbers.includes(x.number ?? 0));
  const shown = s.lines.filter((x) => isFound(x) && (only === null || x.cause === only));
  const ticks = useTicks(data.writable ? shown.map(lineKey).filter((k) => k !== null) : []);
  const ids = (letter: string) => ticks.keys.filter((k) => k.startsWith(letter)).map((k) => Number(k.slice(1)));
  const numbers = ids("n"), removals = ids("r");

  const done = (answer: { message: string; undo?: string }) => {
    setSaid(answer.message ? { text: answer.message, undo: answer.undo } : null);
    ticks.clear();
    reload();
  };
  const failed = (e: unknown) => setSaid({ text: e instanceof Problem ? e.message : String(e), bad: true });
  return {
    ticks, shown, query, search: setQuery, found, numbers, removals, said,
    only, showAll: () => setOnly(null),
    change: (change) => changeMarked(company, key, numbers, change).then(done),
    run: (action) => {
      if (action === "not-this" && (numbers.length || removals.length)) {
        changeMarked(company, key, numbers, { action, removals }).then(done, failed);
      } else if (action !== "not-this" && numbers.length) {
        changeMarked(company, key, numbers, { action }).then(done, failed);
      }
    },
    removed: (action, which = removals) => {
      if (which.length) changeRemoved(company, key, which, action).then(done, failed);
    },
    post: (number) => void changeMarked(company, key, [number], { action: "post" }).then(done, failed),
    // the line stays where it is, a draft still: nothing is said of it but a refusal
    answer: (number, change) => void changeMarked(company, key, [number], change).then(() => done({ message: "" }), failed),
    done,
    failed,
    undo: () => {
      if (said?.undo) undoRemoval(company, key, said.undo).then(done, failed);
    },
  };
}
