/** A cell that picks from a list, as the program's cells (D259): typing narrows the list
 * (the server searches, `i18n.fold`: İ/ı, ə… alike), ↑ ↓ move, Enter or Tab take the
 * highlighted item and go on (Shift — back), Esc gives back what was there. An emptied cell
 * takes nothing. */
import { useEffect, useId, useRef, useState, type KeyboardEvent } from "react";

/** An item of a list: what the cell keeps (its id) and shows. */
export type Choice = { id: number; label: string };

type Props<T extends Choice> = {
  value: T | null;
  shown: (item: T) => string; // what the cell shows of the item it holds
  load: (text: string, signal: AbortSignal) => Promise<T[]>;
  onPick: (item: T | null) => void;
  onDone: (back: boolean) => void; // Enter / Tab: on to the next cell (Shift+Tab — back)
  placeholder: string;
  nothing: string; // «Ничего не найдено»
  label: string;
};

export function Picker<T extends Choice>(props: Props<T>) {
  const { value, shown, load, onPick, onDone } = props;
  const [text, setText] = useState(value ? shown(value) : "");
  const [items, setItems] = useState<T[] | null>(null); // null: the list is closed
  const [current, setCurrent] = useState(0);
  const typed = useRef(false); // the text was typed: it names something to pick
  const listId = useId();

  useEffect(() => {
    if (!typed.current) setText(value ? shown(value) : "");
  }, [value, shown]);

  const ask = useRef<AbortController | null>(null);
  const open = (query: string) => {
    ask.current?.abort();
    const request = new AbortController();
    ask.current = request;
    load(query, request.signal).then(
      (found) => {
        if (request.signal.aborted) return;
        setItems(found);
        setCurrent(0);
      },
      () => undefined,
    );
  };
  useEffect(() => () => ask.current?.abort(), []);

  const close = () => {
    ask.current?.abort();
    setItems(null);
    typed.current = false;
  };
  const pick = (item: T | null) => {
    close();
    setText(item ? shown(item) : "");
    onPick(item);
  };
  /** What Enter / Tab take: the highlighted item of a typed text; an emptied cell —
   * nothing; an untouched one stays as it is. */
  const settle = (): boolean => {
    if (!typed.current) return true;
    if (!text.trim()) {
      pick(null);
      return true;
    }
    const item = items?.[current];
    if (item) {
      pick(item);
      return true;
    }
    return false; // nothing matches: the cell keeps the text and the focus
  };

  const keys = (e: KeyboardEvent<HTMLInputElement>) => {
    if (e.key === "ArrowDown" || e.key === "ArrowUp") {
      e.preventDefault();
      if (items === null) {
        typed.current = true;
        open(text === (value ? shown(value) : "") ? "" : text);
        return;
      }
      const step = e.key === "ArrowDown" ? 1 : -1;
      setCurrent((i) => Math.max(0, Math.min(items.length - 1, i + step)));
    } else if (e.key === "Enter" || e.key === "Tab") {
      if (e.ctrlKey || e.metaKey) return; // Ctrl+Enter: the form posts
      if (!settle()) {
        e.preventDefault();
        return;
      }
      // the form moves the focus itself: a chosen account brings its subconto cells,
      // which the browser's own Tab would jump over
      e.preventDefault();
      onDone(e.shiftKey);
    } else if (e.key === "Escape" && items !== null) {
      e.preventDefault();
      close();
      setText(value ? shown(value) : "");
    }
  };

  const active = items?.[current];
  return (
    <div className="picker">
      <input
        data-field
        value={text}
        placeholder={props.placeholder}
        aria-label={props.label}
        role="combobox"
        aria-expanded={items !== null}
        aria-controls={listId}
        aria-autocomplete="list"
        aria-activedescendant={active ? `${listId}-${active.id}` : undefined}
        onChange={(e) => {
          typed.current = true;
          setText(e.target.value);
          open(e.target.value);
        }}
        onFocus={(e) => e.target.select()}
        onKeyDown={keys}
        onBlur={() => {
          if (typed.current) {
            close();
            setText(value ? shown(value) : ""); // left without a choice: as it was
          }
        }}
      />
      {items !== null && (
        <ul className="choices" id={listId} role="listbox">
          {items.length === 0 && <li className="none">{props.nothing}</li>}
          {items.map((item, i) => (
            <li key={item.id} id={`${listId}-${item.id}`} role="option" aria-selected={i === current}
              className={i === current ? "on" : ""}
              onMouseDown={(e) => {
                e.preventDefault(); // the input keeps the focus
                pick(item);
              }}>
              {item.label}
            </li>
          ))}
        </ul>
      )}
    </div>
  );
}
