/** A statement (D78): its lines with the running balance, the balance at its start and
 * end, and what the bank says. A line opens its document. */
import { Fragment, useEffect, useState } from "react";
import { amount } from "../../shared/lib/amount.ts";
import { companyPath } from "../../shared/lib/address.ts";
import type { OneStatement, StatementLine } from "./api.ts";
import { day } from "../../shared/lib/day.ts";
import { Tick, TickAll, tickKeys } from "../../shared/ui/Tick.tsx";
import { MarkedBar } from "./Marked.tsx";
import { Split } from "./Split.tsx";
import { lineKey, useMarked } from "./useMarked.ts";

const kind = (x: StatementLine) =>
  x.removal !== null ? (x.duplicate ? "removed dup" : "removed") : x.balance === null ? "draft" : x.checked ? "" : "new";

/** ‹ › to the statements beside it; Alt+← / Alt+→ as in the program. */
export function Neighbours({ data }: { data: OneStatement }) {
  const to = (p: OneStatement["before"]) => p && companyPath(data.company, `bank/${data.account.key}/statement`, p);
  const before = to(data.before), after = to(data.after);
  useEffect(() => {
    const keys = (e: KeyboardEvent) => {
      const go = e.altKey && (e.key === "ArrowLeft" ? before : e.key === "ArrowRight" ? after : null);
      if (go) {
        e.preventDefault();
        location.assign(go);
      }
    };
    addEventListener("keydown", keys);
    return () => removeEventListener("keydown", keys);
  }, [before, after]);
  return (
    <div className="neighbours">
      {before ? <a className="plain" href={before} title="Alt+←">‹</a> : <span className="plain off">‹</span>}
      {after ? <a className="plain" href={after} title="Alt+→">›</a> : <span className="plain off">›</span>}
    </div>
  );
}

/** A line can be split into parts (D283): «Разделить» shows on the line the mouse is over,
 * the parts open under it. A draft is a question, and its line offers the answers: post it
 * as it is («Аванс — провести»), or choose the e-qaimə — the same parts, then posted.
 * The table ends with the balance: what a line offers under the mouse is in its purpose. The lines of the bank are ticked — «Отмечено: N» changes them at
 * once (D256); a deleted line stays crossed out, «Восстановить» brings it back (D243). */
export function StatementTable({ data, reload }: { data: OneStatement; reload: () => void }) {
  const { labels, company, statement: s } = data;
  const many = s.from !== s.to; // a period: each line says its day
  const [splitting, setSplitting] = useState<number | null>(null);
  const marked = useMarked(data, reload);
  const { ticks } = marked;
  const write = data.writable;
  const unseen = s.lines.filter((x) => kind(x) === "new").length;
  const before = (many ? 6 : 5) + (write ? 1 : 0); // the cells before the balance
  const tick = (x: StatementLine) => {
    const key = lineKey(x);
    return <td className="tick">{key && <Tick ticks={ticks} id={key} label={`${x.number ?? ""} ${x.counterparty}`} />}</td>;
  };
  const total = (words: string, sum: string) => (
    <tr className="total"><td colSpan={before}>{words}</td><td className="num">{amount(sum)}</td></tr>
  );
  return (
    <>
      <MarkedBar data={data} marked={marked} />
      <div className="wrap" onKeyDown={tickKeys(ticks, () => marked.run("remove"))}>
        <table className="full">
          <thead>
            <tr>
              {write && <th className="tick"><TickAll ticks={ticks} label={labels.tickAll} /></th>}
              {many && <th>{labels.date}</th>}
              <th>{labels.number}</th><th>{labels.counterparty}</th><th>{labels.purpose}</th>
              <th className="num">{labels.moneyIn}</th><th className="num">{labels.moneyOut}</th>
              <th className="num">{labels.remainder}</th>
            </tr>
          </thead>
          <tbody>
            {total(labels.atStart, s.opening)}
            {marked.shown.map((x) => (
              <Fragment key={lineKey(x) ?? `d${x.number}`}>
              <tr className={kind(x)}>
                {write && tick(x)}
                {many && <td className="day">{day(x.date)}</td>}
                <td>{x.number !== null && <a className="link" href={companyPath(company, `doc/${x.number}`)}>{x.number}</a>}</td>
                <td>{x.counterparty}</td>
                <td>
                  {write && (
                    <span className="acts">
                      {x.operation && x.number !== null && splitting !== x.number && !x.answer?.invoices && (
                        <button type="button" className="add" onClick={() => setSplitting(x.number)}>{labels.split}</button>
                      )}
                      {x.removal !== null && (
                        <button type="button" className="add" onClick={() => marked.removed("restore", [x.removal!])}>{labels.restore}</button>
                      )}
                    </span>
                  )}
                  {x.memo}{x.note && !x.answer && <span className="hint"> · {x.note}</span>}
                  {x.answer && x.number !== null && splitting !== x.number && (
                    <span className="waits">
                      {x.note && <span className="tone amber">{x.note}</span>}
                      <button type="button" className="add" onClick={() => marked.post(x.number!)}>{x.answer.post}</button>
                      {x.answer.invoices && (
                        <button type="button" className="add" onClick={() => setSplitting(x.number)}>{labels.chooseInvoice}</button>
                      )}
                    </span>
                  )}
                  {x.removal !== null && <span className="state"> · {x.duplicate ? labels.removedDuplicate : labels.removedLine}</span>}
                </td>
                <td className="num">{amount(x.in)}</td>
                <td className="num">{amount(x.out)}</td>
                <td className="num">{x.balance === null ? "" : amount(x.balance)}</td>
              </tr>
              {splitting !== null && splitting === x.number && (
                <tr className="open">
                  <td colSpan={before + 1}>
                    <Split data={data} number={x.number} answering={x.answer !== null} onClose={() => setSplitting(null)}
                      onSaved={(message) => { setSplitting(null); marked.done({ message: message ?? "" }); }} />
                  </td>
                </tr>
              )}
              </Fragment>
            ))}
            {total(labels.atEnd, s.closing)}
          </tbody>
        </table>
      </div>
      {!data.account.cash && s.words && <p className={`note tone ${s.tone ?? ""}`}>{s.words}</p>}
      {unseen > 0 && ( // the amber strip says what it is (2026-12-10)
        <p className="note"><span className="strip" />{labels.uncheckedLegend.replace("{n}", String(unseen))}{write && ` ${labels.uncheckedHow}`}</p>
      )}
    </>
  );
}
