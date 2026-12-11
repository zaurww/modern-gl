/** The entry form of a journal document in the browser (D259): a new one or a draft. Enter
 * goes to the next cell that applies (an account brings its subconto cells), Enter on the
 * last one starts a new line, Ctrl+Enter posts, F7 shows the postings. While typing the
 * server says whether it would post and where not (D262): the cell is marked once
 * its row is left, or at once after a refused save. Ctrl+Z / Ctrl+Y step back and forth;
 * what is typed is kept in the browser until saved (`useDraft`). Saving is one `Ledger`
 * scenario. */
import { useEffect, useRef, useState, type ClipboardEvent, type FocusEvent, type KeyboardEvent } from "react";
import { flushSync } from "react-dom";
import type { Answer } from "../../shared/api/answer.ts";
import { Problem } from "../../shared/api/http.ts";
import { companyPath } from "../../shared/lib/address.ts";
import { amount } from "../../shared/lib/amount.ts";
import { fromMinor } from "../../shared/lib/money.ts";
import { lastTime, readPasted, saveDocument } from "./api.ts";
import { HeaderAction } from "../../shared/ui/Shell.tsx";
import { EntryLine } from "./EntryLine.tsx";
import {
  body, emptyLine, isEmpty, lineOf, markOf, pasteInto, rowsSent, total, withLastTime,
  type Draft, type Form, type Line, type Mark, type Side,
} from "./entryModel.ts";
import { counts, countedByRow, currencyCells, namesInvoice } from "./lineCells.ts";
import { Preview } from "./Preview.tsx";
import { useCheck } from "./useCheck.ts";
import { useDraft } from "./useDraft.ts";

export type EntryData = Answer & { form: Form };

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
  const state = useDraft(company, form);
  const { date, memo, lines } = state.draft;
  const [restored, setRestored] = useState(state.restored); // said until the next change
  const [refused, setRefused] = useState<Mark | null>(null); // the last save's answer
  const [busy, setBusy] = useState(false);
  const [preview, setPreview] = useState(false);
  const [row, setRow] = useState<number | null>(null); // the row being typed in
  const dirty = useRef(state.restored); // changed and not saved: leaving asks first
  const sheet = useRef<HTMLFormElement>(null);

  const typed = lines.some((line) => !isEmpty(line));
  const check = useCheck(company, typed ? body(form, date, memo, lines, "post") : null);
  const found = check && !check.ok ? markOf(lines, { ...check, message: check.problem }) : null;
  // the rules' answer is shown when the row is left: not while its cells are being filled
  const mark = refused ?? (found && (found.row === null || found.row !== row) ? found : null);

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

  const update = (to: (was: Draft) => Draft, group: string | null = null) => {
    dirty.current = true;
    setRefused(null);
    setRestored(false);
    state.change(to, group);
  };
  const setLines = (to: (was: Line[]) => Line[], group: string | null = null) =>
    update((d) => {
      const lines = to(d.lines);
      return lines === d.lines ? d : { ...d, lines }; // nothing changed: no step
    }, group);
  const change = (i: number, line: Partial<Line>, group: string | null) =>
    setLines((was) => was.map((l, n) => (n === i ? { ...l, ...line } : l)), group);
  /** An element chosen on a side: the other side and the memo as the last time, if the
   * line has none yet when the answer comes (one step: Ctrl+Z takes it back). */
  const picked = (i: number, which: "debit" | "credit", side: Side) => {
    if (!side.account) return;
    const values = side.subconto.map((v) => v?.id ?? null);
    lastTime(company, which, side.account.id, values).then((answer) => {
      if (!answer.found) return;
      setLines((was) => {
        const filled = was[i] && withLastTime(was[i], which, answer.other, answer.memo);
        return filled ? was.map((l, n) => (n === i ? filled : l)) : was;
      });
    }, () => undefined);
  };
  const addLine = () => {
    flushSync(() => setLines((was) => [...was, emptyLine()]));
    const rows = sheet.current?.querySelectorAll("tbody tr[data-row]");
    rows?.[rows.length - 1]?.querySelector<HTMLElement>("[data-field]")?.focus();
  };
  const done = (back: boolean) => moveFrom(document.activeElement!, back, addLine);
  const enter = (e: KeyboardEvent<HTMLElement>) => {
    if (e.key === "Enter" && !e.ctrlKey && !e.metaKey) {
      e.preventDefault();
      done(e.shiftKey);
    }
  };

  const save = async (action: "post" | "draft") => {
    setBusy(true);
    setRefused(null);
    try {
      const number = await saveDocument(company, body(form, date, memo, lines, action));
      dirty.current = false;
      state.forget();
      location.assign(companyPath(company, `doc/${number}`));
    } catch (e) {
      const problem = e instanceof Problem ? e : new Problem(String(e), {});
      setRefused(markOf(lines, problem));
      setBusy(false);
    }
  };

  const keys = (e: KeyboardEvent<HTMLFormElement>) => {
    if (e.key === "Enter" && (e.ctrlKey || e.metaKey)) {
      e.preventDefault();
      void save("post");
    } else if (e.key === "F7") {
      e.preventDefault();
      setPreview((shown) => !shown);
    } else if ((e.ctrlKey || e.metaKey) && (e.key === "z" || e.key === "y" || e.key === "Z")) {
      e.preventDefault(); // the form's steps, not the browser's own undo of one cell
      const back = e.key === "z" && !e.shiftKey;
      setRefused(null);
      setRestored(false);
      if (back) state.undo();
      else state.redo();
    }
  };
  /** Lines copied in Excel (cells with tabs, or several lines): read on the server, put in
   * from the row being typed in — one step; one value goes into the cell as usual. */
  const paste = (e: ClipboardEvent<HTMLFormElement>) => {
    const text = e.clipboardData.getData("text/plain");
    if (!text.trim().includes("\t") && !text.trim().includes("\n")) return;
    e.preventDefault();
    readPasted(company, text).then((found) => {
      setLines((was) => pasteInto(was, row, found.lines.map(lineOf)));
      if (found.errors.length) setRefused({ row: null, cell: null, message: found.errors.join(" · ") });
    }, (problem) => setRefused({ row: null, cell: null, message: String(problem.message ?? problem) }));
  };
  // where the row being typed in is: the focus inside a row of the table
  const follow = (e: FocusEvent<HTMLFormElement>) => {
    const at = (e.target as HTMLElement).closest("tr[data-row]")?.getAttribute("data-row");
    setRow(at == null ? null : Number(at));
  };

  // the extra columns, when a line of the document has such cells; the server's counting
  const columns = {
    quantity: lines.some(counts),
    currency: lines.some((l) => currencyCells(l) !== "none"),
    invoice: lines.some(namesInvoice),
  };
  const extra = (columns.quantity ? 1 : 0) + (columns.currency ? 3 : 0);
  const after = columns.invoice ? 1 : 0; // after the memo
  const counted = countedByRow(rowsSent(lines), check?.lines ?? []);
  const sum = total(lines, (i) => counted.get(i)?.amount ?? null);
  const general = mark && mark.row === null ? mark : null; // not of a row: under the bar
  return (
    <form className="entry" ref={sheet} onSubmit={(e) => e.preventDefault()} onKeyDown={keys} onFocus={follow}
      onPaste={paste}>
      <div className="bar">
        <input data-field type="date" aria-label={labels.date} value={date} onKeyDown={enter}
          className={general?.cell === "date" ? "bad" : undefined}
          onChange={(e) => update((d) => ({ ...d, date: e.target.value }), "date")} />
        <input data-field className="memo" aria-label={labels.memo} placeholder={labels.memo} value={memo}
          onKeyDown={enter} onChange={(e) => update((d) => ({ ...d, memo: e.target.value }), "memo")} />
      </div>
      <HeaderAction>
        {!form.posted && (
          <button type="button" className="plain" disabled={busy} onClick={() => void save("draft")}>
            {labels.saveDraft}
          </button>
        )}
        <button type="button" className="primary" disabled={busy} onClick={() => void save("post")}>
          {labels.post}
        </button>
      </HeaderAction>
      {/* always there: the table does not jump when the answer comes or goes */}
      <p className={general ? "check status bad" : "check status ok"} role={general ? "alert" : undefined}
        title={general ? undefined : labels.previewHint}>
        {general ? general.message : restored ? labels.restored : check?.ok ? labels.willPost : ""}
      </p>
      <div className="wrap">
        <table className="full sheet">
          <thead>
            <tr>
              <th className="n">№</th>
              <th>{labels.debitFull}</th><th>{labels.subconto}</th>
              <th>{labels.creditFull}</th><th>{labels.subconto}</th>
              {columns.quantity && <th className="num">{labels.quantity}</th>}
              {columns.currency && <>
                <th>{labels.currency}</th><th className="num">{labels.inCurrency}</th>
                <th className="num">{labels.rate}</th>
              </>}
              <th className="num">{labels.sum}</th><th>{labels.memo}</th>
              {columns.invoice && <th>{labels.invoice}</th>}
              <th />
            </tr>
          </thead>
          <tbody>
            {lines.map((line, i) => (
              <EntryLine key={i} company={company} labels={labels} line={line} row={i}
                single={lines.length === 1} mark={mark?.row === i ? mark : null}
                columns={columns} width={7 + extra + after} counted={counted.get(i) ?? null} date={date}
                change={(part, group) => change(i, part, group)} done={done} enter={enter}
                picked={(which, side) => picked(i, which, side)}
                remove={() => setLines((was) => was.filter((_, n) => n !== i))} />
            ))}
          </tbody>
          <tfoot>
            <tr className="total">
              <td colSpan={5 + extra}>
                <button type="button" className="add" onClick={addLine}>{labels.addLine}</button>
              </td>
              <td className="num">{sum === null ? "?" : amount(fromMinor(sum))}</td>
              <td colSpan={2 + after} />
            </tr>
          </tfoot>
        </table>
      </div>
      {preview && check?.ok && <Preview postings={check.postings} labels={labels} />}
      {preview && check && !check.ok && <p className="check bad">{labels.wontPost}: {check.problem}</p>}
    </form>
  );
}
