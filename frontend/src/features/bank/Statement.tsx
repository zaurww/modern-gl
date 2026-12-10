/** A statement (D78): its lines with the running balance, the balance at its start and
 * end, and what the bank says. A line opens its document. */
import { Fragment, useEffect, useState } from "react";
import { amount } from "../../shared/lib/amount.ts";
import { companyPath } from "../../shared/lib/address.ts";
import type { OneStatement, StatementLine } from "./api.ts";
import { day } from "../../shared/lib/day.ts";
import { Split } from "./Split.tsx";

const kind = (x: StatementLine) => (x.number === null || x.balance === null ? "draft" : x.checked ? "" : "new");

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

/** A line can be split into parts (D283): «Разделить» shows on the line the
 * mouse is over, the parts open under it. */
export function StatementTable({ data, reload }: { data: OneStatement; reload: () => void }) {
  const { labels, company, statement: s } = data;
  const many = s.from !== s.to; // a period: each line says its day
  const [splitting, setSplitting] = useState<number | null>(null);
  const width = (many ? 7 : 6) + (data.writable ? 1 : 0);
  return (
    <>
      <div className="wrap">
        <table className="full">
          <thead>
            <tr>
              {many && <th>{labels.date}</th>}
              <th>{labels.number}</th><th>{labels.counterparty}</th><th>{labels.purpose}</th>
              <th className="num">{labels.moneyIn}</th><th className="num">{labels.moneyOut}</th>
              <th className="num">{labels.remainder}</th>
              {data.writable && <th className="act" />}
            </tr>
          </thead>
          <tbody>
            <tr className="total"><td colSpan={many ? 6 : 5}>{labels.atStart}</td><td className="num">{amount(s.opening)}</td>{data.writable && <td />}</tr>
            {s.lines.map((x, i) => (
              <Fragment key={`${x.number}-${i}`}>
              <tr className={kind(x)}>
                {many && <td className="day">{day(x.date)}</td>}
                <td>{x.number !== null && <a className="link" href={companyPath(company, `doc/${x.number}`)}>{x.number}</a>}</td>
                <td>{x.counterparty}</td>
                <td>{x.memo}{x.note && <span className="hint"> · {x.note}</span>}</td>
                <td className="num">{amount(x.in)}</td>
                <td className="num">{amount(x.out)}</td>
                <td className="num">{x.balance === null ? "" : amount(x.balance)}</td>
                {data.writable && (
                  <td className="act">
                    {x.number !== null && splitting !== x.number && (
                      <button type="button" className="add" onClick={() => setSplitting(x.number)}>{labels.split}</button>
                    )}
                  </td>
                )}
              </tr>
              {splitting !== null && splitting === x.number && (
                <tr className="open">
                  <td colSpan={width}>
                    <Split data={data} number={x.number} onClose={() => setSplitting(null)}
                      onSaved={() => { setSplitting(null); reload(); }} />
                  </td>
                </tr>
              )}
              </Fragment>
            ))}
            <tr className="total"><td colSpan={many ? 6 : 5}>{labels.atEnd}</td><td className="num">{amount(s.closing)}</td>{data.writable && <td />}</tr>
          </tbody>
        </table>
      </div>
      {!data.account.cash && s.words && <p className={`note tone ${s.tone ?? ""}`}>{s.words}</p>}
    </>
  );
}
