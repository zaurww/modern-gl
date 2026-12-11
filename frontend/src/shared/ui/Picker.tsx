/** A cell that picks from a list, as the program's cells (D259): typing narrows the list
 * (the server searches, `i18n.fold`: İ/ı, ə… alike), ↑ ↓ move, Enter or Tab take the
 * highlighted item and go on (Shift — back), Esc gives back what was there. An emptied cell
 * takes nothing. Enter before the list came waits for it, holding the keys typed meanwhile
 * for the next cells (`keyQueue`). */
import { useEffect, useId, useRef, useState, type KeyboardEvent } from "react";
import { holdKeysUntil } from "./keyQueue.ts";

/** An item of a list: what the cell keeps (its id) and shows. */
export type Choice = { id: number; label: string };

type Props<T extends Choice> = {
  value: T | null;
  shown: (item: T) => string; // what the cell shows of the item it holds
  detail?: (item: T) => string; // said beside an item of the list, in grey
  load: (text: string, signal: AbortSignal) => Promise<T[]>;
  onPick: (item: T | null) => void;
  onDone: (back: boolean) => void; // Enter / Tab: on to the next cell (Shift+Tab — back)
  placeholder: string;
  nothing: string; // «Ничего не найдено»
  label: string;
  /** The cell was opened by a button («Выбрать счёт…»): it takes the focus and shows its
   * list at once — no second click (2026-12-11); left without a choice, it is done. */
  start?: boolean;
  bad?: boolean; // the rules found this cell wrong: marked, the words are beside it
  /** A name the list lacks may be added: the last row offers it (`offer(text)` — its
   * words), taking it asks the server (`make`), which gives the element (or the one
   * entered already). null — the server refused: the cell keeps the text. */
  create?: { offer: (text: string) => string; make: (text: string) => Promise<T | null> };
};

export function Picker<T extends Choice>(props: Props<T>) {
  const { value, shown, load, onPick, onDone } = props;
  const [text, setText] = useState(value ? shown(value) : "");
  const [items, setItems] = useState<T[] | null>(null); // null: the list is closed
  const [current, setCurrent] = useState(0);
  const typed = useRef(false); // the text was typed: it names something to pick
  const walked = useRef(false); // ↑ ↓ moved in the list: the highlighted item is the choice
  const listId = useId();

  const input = useRef<HTMLInputElement>(null);
  useEffect(() => {
    if (typed.current) return;
    setText(value ? shown(value) : "");
    // filled from elsewhere (as the last time) while the cell is in focus: typing replaces it
    // (asked again a frame later: `select()` would take the focus back from the next cell)
    const own = () => document.activeElement === input.current;
    if (own()) requestAnimationFrame(() => own() && input.current?.select());
  }, [value, shown]);

  const ask = useRef<AbortController | null>(null);
  const waiting = useRef<Promise<unknown>>(Promise.resolve()); // the list being asked
  const loaded = useRef<{ text: string; items: T[] } | null>(null); // the last list, for what
  const asked = useRef<string | null>(null); // the text of the last list asked
  const open = (query: string) => {
    asked.current = query;
    ask.current?.abort();
    const request = new AbortController();
    ask.current = request;
    waiting.current = load(query, request.signal).then(
      (found) => {
        if (request.signal.aborted) return;
        loaded.current = { text: query, items: found };
        setItems(found);
        setCurrent(0);
      },
      () => undefined,
    );
  };
  useEffect(() => () => ask.current?.abort(), []);
  useEffect(() => {
    if (!props.start) return;
    input.current?.focus();
    typed.current = true;
    open("");
  }, []);

  const close = () => {
    ask.current?.abort();
    asked.current = null;
    loaded.current = null;
    setItems(null);
    typed.current = false;
    walked.current = false;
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
      pick(walked.current ? (items?.[current] ?? null) : null); // emptied: nothing
      return true;
    }
    const item = items?.[current];
    if (item) {
      pick(item);
      return true;
    }
    return false; // nothing matches: the cell keeps the text and the focus
  };

  /** The typed name added (or found) by the server, then the cell moves on. */
  const add = (name: string, then: () => void) => {
    const made = props.create!.make(name.trim()).then((item) => {
      if (item) pick(item);
      return item;
    });
    holdKeysUntil(made, () => {
      if (document.activeElement === input.current && !typed.current) then();
    });
  };
  // the row «+ add» after the list's items: a typed name, a list that offers adding
  const adding = Boolean(props.create && typed.current && text.trim());
  const last = (items?.length ?? 0) + (adding ? 1 : 0) - 1;

  const keys = (e: KeyboardEvent<HTMLInputElement>) => {
    if (e.key === "ArrowDown" || e.key === "ArrowUp") {
      e.preventDefault();
      walked.current = true; // the list opened or walked by ↓ ↑: Enter takes the highlighted
      if (items === null) {
        typed.current = true;
        open(text === (value ? shown(value) : "") ? "" : text);
        return;
      }
      const step = e.key === "ArrowDown" ? 1 : -1;
      setCurrent((i) => Math.max(0, Math.min(last, i + step)));
    } else if (e.key === "Enter" || e.key === "Tab") {
      if (e.ctrlKey || e.metaKey) return; // Ctrl+Enter: the form posts
      const query = asked.current;
      if (typed.current && query !== null && loaded.current?.text !== query) {
        // the list asked last has not come yet: wait for it, the keys typed meanwhile kept
        e.preventDefault();
        const back = e.shiftKey;
        const emptied = !e.currentTarget.value.trim() && !walked.current;
        holdKeysUntil(waiting.current, () => {
          const first = loaded.current?.text === query ? loaded.current.items[0] : undefined;
          if (!emptied && !first && props.create) return add(query, () => onDone(back));
          if (!emptied && !first) return; // nothing matches: the cell keeps the text and the focus
          pick(emptied ? null : (first ?? null));
          onDone(back);
        });
        return;
      }
      if (!settle()) {
        e.preventDefault();
        const back = e.shiftKey;
        if (adding) add(text, () => onDone(back)); // the row «+ add» (or the only one)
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
  const activeId = active ? `${listId}-${active.id}` : adding && current === items?.length ? `${listId}-new` : undefined;
  return (
    <div className={props.bad ? "picker bad" : "picker"}>
      <input
        ref={input}
        data-field
        value={text}
        placeholder={props.placeholder}
        aria-label={props.label}
        aria-invalid={props.bad || undefined}
        role="combobox"
        aria-expanded={items !== null}
        aria-controls={listId}
        aria-autocomplete="list"
        aria-activedescendant={activeId}
        onChange={(e) => {
          typed.current = true;
          walked.current = false;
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
          if (props.start) onDone(false);
        }}
      />
      {items !== null && (
        <ul className="choices" id={listId} role="listbox">
          {items.length === 0 && !adding && <li className="none">{props.nothing}</li>}
          {items.map((item, i) => (
            <li key={item.id} id={`${listId}-${item.id}`} role="option" aria-selected={i === current}
              className={i === current ? "on" : ""}
              onMouseDown={(e) => {
                e.preventDefault(); // the input keeps the focus
                pick(item);
              }}>
              {item.label}
              {props.detail?.(item) && <span className="detail">{props.detail(item)}</span>}
            </li>
          ))}
          {adding && (
            <li id={`${listId}-new`} role="option" aria-selected={current === items.length}
              className={current === items.length ? "new on" : "new"}
              onMouseDown={(e) => {
                e.preventDefault();
                add(text, () => undefined);
              }}>
              {props.create!.offer(text.trim())}
            </li>
          )}
        </ul>
      )}
    </div>
  );
}
