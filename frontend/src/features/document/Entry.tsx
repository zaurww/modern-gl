/** The entry form of a journal document in the browser (D259, a trial): a new one or a
 * draft. Enter goes to the next cell that applies (an account brings its subconto cells),
 * Enter on the last one starts a new line, Ctrl+Enter posts. Saving is one `Ledger`
 * scenario on the server: a document that does not post leaves nothing. */
import { useEffect, useRef, useState, type KeyboardEvent } from "react";
import { flushSync } from "react-dom";
import { amount } from "../../shared/lib/amount.ts";
import { companyPath } from "../../shared/lib/address.ts";
import type { Answer } from "../../shared/api/answer.ts";
import { choices, saveDocument } from "./api.ts";
import {
  body, emptyLine, ownerOf, total, withAccount,
  type AccountChoice, type Form, type Line, type Side,
} from "./entryModel.ts";
import { fromMinor } from "../../shared/lib/money.ts";
import { Picker, type Choice } from "../../shared/ui/Picker.tsx";

export type EntryData = Answer & { form: Form };

const label = (item: Choice) => item.label;

/** The focus to the cell after (or before) `from` — at once: what is typed next goes
 * there, however fast. A cell's choice is already on the page (`flushSync` in `onPick`),
 * so the subconto cells an account brings are among the next ones. */
function moveFrom(from: Element, back: boolean, atEnd: () => void) {
  const fields = [...document.querySelectorAll<HTMLElement>("form.entry [data-field]")];
  const next = fields[fields.indexOf(from as HTMLElement) + (back ? -1 : 1)];
  if (next) next.focus();
  else if (!back) atEnd();
}

export function DocumentEntry({ data }: { data: EntryData }) {
  const { labels, form, company } = data;
  const [date, setDate] = useState(form.date);
  const [memo, setMemo] = useState(form.memo);
  const [lines, setLines] = useState<Line[]>(form.lines.length ? form.lines : [emptyLine()]);
  const [problem, setProblem] = useState("");
  const [busy, setBusy] = useState(false);
  const dirty = useRef(false); // changed and not saved: leaving asks first
  const setDirty = (value: boolean) => {
    dirty.current = value;
  };
  const sheet = useRef<HTMLFormElement>(null);

  useEffect(() => {
    // the first cell is open for typing: a new document starts at its debit
    sheet.current?.querySelector<HTMLElement>("tbody [data-field]")?.focus();
  }, []);
  useEffect(() => {
    const ask = (e: BeforeUnloadEvent) => {
      if (dirty.current) e.preventDefault(); // «leave without saving?»
    };
    addEventListener("beforeunload", ask);
    return () => removeEventListener("beforeunload", ask);
  }, []);

  const change = (i: number, line: Partial<Line>) => {
    setDirty(true);
    setLines((was) => was.map((l, n) => (n === i ? { ...l, ...line } : l)));
  };
  const addLine = () => {
    setDirty(true);
    flushSync(() => setLines((was) => [...was, emptyLine()]));
    const rows = sheet.current?.querySelectorAll("tbody tr");
    rows?.[rows.length - 1]?.querySelector<HTMLElement>("[data-field]")?.focus();
  };
  const done = (from: Element, back: boolean) => moveFrom(from, back, addLine);
  const enter = (e: KeyboardEvent<HTMLElement>) => {
    if (e.key === "Enter" && !e.ctrlKey && !e.metaKey) {
      e.preventDefault();
      done(e.currentTarget, e.shiftKey);
    }
  };

  const save = async (action: "post" | "draft") => {
    setBusy(true);
    setProblem("");
    try {
      const number = await saveDocument(company, body(form, date, memo, lines, action));
      setDirty(false);
      location.assign(companyPath(company, `doc/${number}`));
    } catch (e) {
      setProblem(e instanceof Error ? e.message : String(e));
      setBusy(false);
    }
  };

  const sidePickers = (i: number, which: "debit" | "credit") => {
    const side = lines[i][which];
    const account = (
      <Picker<AccountChoice>
        value={side.account}
        shown={label}
        label={which === "debit" ? labels.debitFull : labels.creditFull}
        placeholder=""
        nothing={labels.noMatches}
        load={(q, signal) => choices<AccountChoice>(company, { what: "account", q }, signal)}
        onPick={(a) => flushSync(() => change(i, { [which]: withAccount(a) }))}
        onDone={(back) => done(document.activeElement!, back)}
      />
    );
    const subconto = (side.account?.subconto ?? []).map((position) => (
      <Picker<Choice>
        key={position.pos}
        value={side.subconto[position.pos]}
        shown={label}
        label={position.name}
        placeholder={position.name}
        nothing={labels.noMatches}
        load={(q, signal) => choices<Choice>(company, {
          what: "value", kind: String(position.kind), owner: String(ownerOf(side, position) ?? ""), q,
        }, signal)}
        onPick={(v) => {
          const values = side.subconto.map((was, pos) => (pos === position.pos ? v : was));
          flushSync(() => change(i, { [which]: { ...side, subconto: values } satisfies Side }));
        }}
        onDone={(back) => done(document.activeElement!, back)}
      />
    ));
    return [<td key={which}>{account}</td>, <td key={`${which}-sc`} className="sc">{subconto}</td>];
  };

  const sum = total(lines);
  return (
    <form className="entry" ref={sheet} onSubmit={(e) => e.preventDefault()}
      onKeyDown={(e) => {
        if (e.key === "Enter" && (e.ctrlKey || e.metaKey)) {
          e.preventDefault();
          void save("post");
        }
      }}>
      <div className="bar">
        <input data-field type="date" aria-label={labels.date} value={date} onKeyDown={enter}
          onChange={(e) => { setDirty(true); setDate(e.target.value); }} />
        <input data-field className="memo" aria-label={labels.memo} placeholder={labels.memo} value={memo}
          onKeyDown={enter} onChange={(e) => { setDirty(true); setMemo(e.target.value); }} />
        <span className="grow" />
        <button type="button" className="plain" disabled={busy} onClick={() => void save("draft")}>
          {labels.saveDraft}
        </button>
        <button type="button" className="primary" disabled={busy} onClick={() => void save("post")}>
          {labels.post}
        </button>
      </div>
      {problem && <p className="check bad" role="alert">{problem}</p>}
      <div className="wrap">
        <table className="full sheet">
          <thead>
            <tr>
              <th className="n">№</th>
              <th>{labels.debitFull}</th><th>{labels.subconto}</th>
              <th>{labels.creditFull}</th><th>{labels.subconto}</th>
              <th className="num">{labels.sum}</th><th>{labels.memo}</th><th />
            </tr>
          </thead>
          <tbody>
            {lines.map((line, i) => (
              <tr key={i}>
                <td className="n">{i + 1}</td>
                {sidePickers(i, "debit")}
                {sidePickers(i, "credit")}
                <td className="num">
                  <input data-field className="num" inputMode="decimal" aria-label={labels.sum} value={line.amount}
                    onKeyDown={enter} onChange={(e) => change(i, { amount: e.target.value })} />
                </td>
                <td>
                  <input data-field aria-label={labels.memo} value={line.memo}
                    onKeyDown={enter} onChange={(e) => change(i, { memo: e.target.value })} />
                </td>
                <td className="n">
                  <button type="button" className="remove" tabIndex={-1} title={labels.removeLine}
                    aria-label={labels.removeLine} disabled={lines.length === 1}
                    onClick={() => { setDirty(true); setLines((was) => was.filter((_, n) => n !== i)); }}>×</button>
                </td>
              </tr>
            ))}
          </tbody>
          <tfoot>
            <tr className="total">
              <td colSpan={5}>
                <button type="button" className="add" onClick={addLine}>{labels.addLine}</button>
              </td>
              <td className="num">{sum === null ? "?" : amount(fromMinor(sum))}</td>
              <td colSpan={2} />
            </tr>
          </tfoot>
        </table>
      </div>
    </form>
  );
}
