/** The marks of a table's rows (D285: a table «as Excel» — one element for every page):
 * which rows are ticked, and the row ticked last — Shift and a click give every row from
 * it to the clicked one the same state. Rows are known by their keys, in the order shown. */
export type Marks = { keys: ReadonlySet<string>; anchor: string | null };

export const none: Marks = { keys: new Set(), anchor: null };

/** A click on a row's tick; `range` — with Shift: the rows between the last click and this. */
export function toggle(marks: Marks, key: string, order: readonly string[], range: boolean): Marks {
  const on = !marks.keys.has(key);
  const keys = new Set(marks.keys);
  const [from, to] = [marks.anchor === null ? -1 : order.indexOf(marks.anchor), order.indexOf(key)];
  const span = range && from >= 0 && to >= 0 ? order.slice(Math.min(from, to), Math.max(from, to) + 1) : [key];
  for (const k of span) {
    if (on) keys.add(k);
    else keys.delete(k);
  }
  return { keys, anchor: key };
}

/** The tick of the heading: all the rows, or — when all are ticked — none. */
export function allOrNone(marks: Marks, order: readonly string[]): Marks {
  const all = order.length > 0 && order.every((k) => marks.keys.has(k));
  return all ? none : { keys: new Set(order), anchor: null };
}

/** These rows ticked too («Отметить найденные»). */
export function add(marks: Marks, keys: readonly string[]): Marks {
  return { keys: new Set([...marks.keys, ...keys]), anchor: marks.anchor };
}

/** The marks of the rows still there: a row that went (deleted, changed) leaves them. */
export function kept(marks: Marks, order: readonly string[]): Marks {
  const there = new Set(order);
  if ([...marks.keys].every((k) => there.has(k))) return marks;
  return {
    keys: new Set([...marks.keys].filter((k) => there.has(k))),
    anchor: marks.anchor !== null && there.has(marks.anchor) ? marks.anchor : null,
  };
}
