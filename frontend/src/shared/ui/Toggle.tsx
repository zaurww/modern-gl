/** The chevron of a row that opens by place (Lucide «chevron-right», ISC): → opens,
 * ← folds, as in the program. */
import type { KeyboardEvent } from "react";
import type { Labels } from "../api/answer.ts";

export function Toggle({ open, labels, onToggle }: { open: boolean; labels: Labels; onToggle: (open: boolean) => void }) {
  const keys = (e: KeyboardEvent) => {
    if (e.key === "ArrowRight" && !open) onToggle(true);
    else if (e.key === "ArrowLeft" && open) onToggle(false);
    else return;
    e.preventDefault();
  };
  return (
    <button type="button" className={open ? "toggle open" : "toggle"} aria-expanded={open}
      aria-label={open ? labels.collapse : labels.expand} title={open ? labels.collapse : labels.expand}
      onClick={() => onToggle(!open)} onKeyDown={keys}>
      <svg viewBox="0 0 24 24" width="14" height="14" fill="none" stroke="currentColor" strokeWidth="2"
        strokeLinecap="round" strokeLinejoin="round" aria-hidden="true"><path d="m9 18 6-6-6-6" /></svg>
    </button>
  );
}
