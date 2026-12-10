/** «⋯» of a page header (D86): the actions besides the one blue button. An item may ask
 * first — its question shows in the same panel, never in a modal window. With `text` the
 * button says it instead of «⋯» («Отмечено: 3» over a table), its panel opens to the right. */
import { useEffect, useRef, useState, type ReactNode } from "react";

export type MoreItem = { label: string; run?: () => void; ask?: (close: () => void) => ReactNode };

export function More({ items, label, text }: { items: MoreItem[]; label: string; text?: string }) {
  const [open, setOpen] = useState(false);
  const [asking, setAsking] = useState<MoreItem | null>(null);
  const box = useRef<HTMLDivElement>(null);
  const close = () => {
    setOpen(false);
    setAsking(null);
  };
  useEffect(() => {
    if (!open) return;
    const outside = (e: MouseEvent) => {
      if (!box.current?.contains(e.target as Node)) close();
    };
    const escape = (e: KeyboardEvent) => e.key === "Escape" && close();
    addEventListener("mousedown", outside);
    addEventListener("keydown", escape);
    return () => {
      removeEventListener("mousedown", outside);
      removeEventListener("keydown", escape);
    };
  }, [open]);
  if (!items.length) return null;
  return (
    <div className={text ? "more left" : "more"} ref={box}>
      <button type="button" className="plain" aria-label={label} title={label} aria-expanded={open}
        onClick={() => (open ? close() : setOpen(true))}>{text ?? "⋯"}</button>
      {open && (
        <div className="pop" role="menu">
          {asking ? asking.ask!(close) : items.map((item) => (
            <button key={item.label} type="button" role="menuitem" className="item"
              onClick={() => (item.ask ? setAsking(item) : (close(), item.run?.()))}>
              {item.label}
            </button>
          ))}
        </div>
      )}
    </div>
  );
}
