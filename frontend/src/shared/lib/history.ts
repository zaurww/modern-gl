/** Undo and redo of a form (Ctrl+Z, Ctrl+Y): its states, the steps back and forward. Typing
 * in one cell is one step (`group`, while the pauses are short); a pick, a new or removed
 * line — a step each. */

export type History<T> = {
  past: T[];
  present: T;
  future: T[];
  group: string | null; // what the last step was typing in
  at: number; // when, ms
};

const LIMIT = 200; // steps kept back
export const GROUP_PAUSE = 1000; // ms: a longer pause in typing starts a new step

export const start = <T>(present: T): History<T> => ({ past: [], present, future: [], group: null, at: 0 });

export function record<T>(h: History<T>, next: T, group: string | null, now: number): History<T> {
  if (Object.is(next, h.present)) return h;
  const joins = group !== null && group === h.group && now - h.at < GROUP_PAUSE;
  return {
    past: joins ? h.past : [...h.past, h.present].slice(-LIMIT),
    present: next,
    future: [],
    group,
    at: now,
  };
}

export function undo<T>(h: History<T>): History<T> {
  if (!h.past.length) return h;
  return { past: h.past.slice(0, -1), present: h.past[h.past.length - 1], future: [h.present, ...h.future], group: null, at: 0 };
}

export function redo<T>(h: History<T>): History<T> {
  if (!h.future.length) return h;
  return { past: [...h.past, h.present], present: h.future[0], future: h.future.slice(1), group: null, at: 0 };
}
