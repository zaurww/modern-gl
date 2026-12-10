/** The ticks of a table's rows (D285: one element for every page): a tick in each row and
 * one in the heading — all or none; Shift and a click tick the rows in between; ↑ ↓ walk
 * the ticks, Space ticks, Ctrl+A — all, Esc — none, Del — what the page does with the
 * ticked. The rules are `shared/lib/marks`. */
import { useEffect, useState, type ChangeEvent, type KeyboardEvent } from "react";
import { add, allOrNone, kept, none, toggle, type Marks } from "../lib/marks.ts";

export type Ticks = {
  keys: string[]; // the ticked rows, in the order shown
  count: number;
  has: (key: string) => boolean;
  toggle: (key: string, range: boolean) => void;
  all: () => void;
  add: (keys: string[]) => void;
  clear: () => void;
  every: boolean; // all the rows are ticked
};

/** The ticks of the rows `order` (their keys as shown); a row that goes loses its tick. */
export function useTicks(order: string[]): Ticks {
  const [marks, setMarks] = useState<Marks>(none);
  const shown = order.join("\n");
  useEffect(() => setMarks((was) => kept(was, order)), [shown]);
  const keys = order.filter((k) => marks.keys.has(k));
  return {
    keys,
    count: keys.length,
    has: (key) => marks.keys.has(key),
    toggle: (key, range) => setMarks((was) => toggle(was, key, order, range)),
    all: () => setMarks((was) => allOrNone(was, order)),
    add: (more) => setMarks((was) => add(was, more.filter((k) => order.includes(k)))),
    clear: () => setMarks(none),
    every: order.length > 0 && keys.length === order.length,
  };
}

/** The tick of a row. */
export function Tick({ ticks, id, label }: { ticks: Ticks; id: string; label: string }) {
  const change = (e: ChangeEvent<HTMLInputElement>) => ticks.toggle(id, (e.nativeEvent as MouseEvent).shiftKey === true);
  return <input type="checkbox" data-tick aria-label={label} checked={ticks.has(id)} onChange={change} />;
}

/** The tick of the heading: all the rows, or none. */
export function TickAll({ ticks, label }: { ticks: Ticks; label: string }) {
  return <input type="checkbox" data-tick aria-label={label} title={label} checked={ticks.every} onChange={ticks.all} />;
}

/** The keys of a table with ticks (on what wraps it). */
export function tickKeys(ticks: Ticks, onDelete?: () => void) {
  return (e: KeyboardEvent<HTMLElement>) => {
    const at = e.target as HTMLElement;
    const onTick = at.matches("[data-tick]");
    if (onTick && (e.key === "ArrowDown" || e.key === "ArrowUp")) {
      e.preventDefault();
      const all = [...e.currentTarget.querySelectorAll<HTMLElement>("[data-tick]")];
      all[all.indexOf(at) + (e.key === "ArrowDown" ? 1 : -1)]?.focus();
    } else if (onTick && (e.ctrlKey || e.metaKey) && e.code === "KeyA") {
      e.preventDefault();
      if (!ticks.every) ticks.all();
    } else if (!ticks.count || at.matches("input:not([data-tick]),select,textarea")) {
      return; // typing in a cell of the row: its own keys
    } else if (e.key === "Escape") {
      e.preventDefault();
      ticks.clear();
    } else if (e.key === "Delete" && onDelete) {
      e.preventDefault();
      onDelete();
    }
  };
}
