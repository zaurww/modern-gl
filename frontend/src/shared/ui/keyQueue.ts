/** Typing ahead of the server: a cell that waits for its list (Enter pressed before the
 * matches came) holds the keys typed meanwhile and plays them, in order, once it has moved
 * on — to the cells they were meant for. However fast one types, nothing goes astray. */

type Held = { key: string; shift: boolean };

const HELD = new Set(["Enter", "Tab", "Backspace", "ArrowDown", "ArrowUp", "Escape"]);

let holding: Held[] | null = null; // the keys held while a cell waits; null — none waits

const printable = (e: KeyboardEvent) => e.key.length === 1 && !e.ctrlKey && !e.metaKey && !e.altKey;

function hold(e: KeyboardEvent) {
  if (holding === null) return;
  if (printable(e) || HELD.has(e.key)) {
    holding.push({ key: e.key, shift: e.shiftKey });
    e.preventDefault();
    e.stopPropagation();
  }
}

/** Hold the keys until `waiting` settles, then `then()` (the cell picks and moves on) and
 * play them into whatever has the focus. A wait that starts while they play takes the
 * rest of them over. */
export function holdKeysUntil(waiting: Promise<unknown>, then: () => void) {
  const own: Held[] = holding ?? [];
  if (holding === null) {
    holding = own;
    addEventListener("keydown", hold, true);
  }
  const done = () => {
    if (holding !== own) return; // a newer wait took the keys over
    removeEventListener("keydown", hold, true);
    holding = null;
    then();
    play(own);
  };
  waiting.then(done, done);
}

export const isHolding = () => holding !== null;

function play(keys: Held[]) {
  for (let i = 0; i < keys.length; i++) {
    if (holding !== null) {
      holding.push(...keys.slice(i)); // a cell waits again: the rest is its
      return;
    }
    const target = document.activeElement;
    if (!(target instanceof HTMLInputElement)) return;
    const { key, shift } = keys[i];
    if (key.length === 1 || key === "Backspace") type(target, key);
    else target.dispatchEvent(new KeyboardEvent("keydown", { key, shiftKey: shift, bubbles: true, cancelable: true }));
  }
}

/** A key into an input as the browser would: over the selection, the caret after it. */
function type(input: HTMLInputElement, key: string) {
  const start = input.selectionStart ?? input.value.length;
  const end = input.selectionEnd ?? start;
  const erase = key === "Backspace";
  const from = erase && start === end ? Math.max(0, start - 1) : start;
  const value = input.value.slice(0, from) + (erase ? "" : key) + input.value.slice(end);
  const setter = Object.getOwnPropertyDescriptor(HTMLInputElement.prototype, "value")?.set;
  setter?.call(input, value); // React reads the value the input event brings
  input.dispatchEvent(new Event("input", { bubbles: true }));
  const caret = from + (erase ? 0 : 1);
  input.setSelectionRange(caret, caret);
}
