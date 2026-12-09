/** The form's state: Ctrl+Z / Ctrl+Y through its steps, kept in the browser until saved
 * (`autosave`). Typing back over a kept draft is one step: Ctrl+Z gives the saved one. */
import { useEffect, useRef, useState } from "react";
import { record, redo, start, undo, type History } from "../../shared/lib/history.ts";
import { keyOf, kept, restored, storage } from "./autosave.ts";
import { draftOf, lineOf, type Draft, type Form } from "./entryModel.ts";

export type DraftState = {
  draft: Draft;
  restored: boolean; // the form came back with what was typed and not saved
  /** A change; `group` — the cell typed in (one step while typing), null — a step of its own. */
  change: (update: (was: Draft) => Draft, group?: string | null) => void;
  undo: () => void;
  redo: () => void;
  forget: () => void; // saved: nothing to keep any more
};

export function useDraft(company: string, form: Form): DraftState {
  const key = keyOf(company, form.number);
  const base = JSON.stringify(form);
  const [first] = useState(() => {
    const saved = draftOf(form);
    const kept = restored(storage.read(key), base);
    const back = kept && { ...kept, lines: kept.lines.map(lineOf) }; // kept before new cells came
    return { back: back !== null, history: back ? record(start(saved), back, null, 0) : start(saved) };
  });
  const [history, setHistory] = useState<History<Draft>>(first.history);
  const saved = useRef(false);

  useEffect(() => {
    if (saved.current) return;
    // back at the saved one (no steps): nothing to keep
    storage.write(key, history.past.length ? kept(base, history.present) : null);
  }, [history, key, base]);

  return {
    draft: history.present,
    restored: first.back,
    change: (update, group = null) => setHistory((h) => record(h, update(h.present), group, Date.now())),
    undo: () => setHistory(undo),
    redo: () => setHistory(redo),
    forget: () => {
      saved.current = true;
      storage.write(key, null);
    },
  };
}
