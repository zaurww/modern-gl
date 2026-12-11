/** Nothing is left to load: how the period agrees with the portal (D118) — the words, the
 * rows that differ, and «Отметить сверенным» when it agrees: a change seen later, on the
 * portal or in the books, is warned about. */
import { useState } from "react";
import type { Answer } from "../../shared/api/answer.ts";
import { Problem } from "../../shared/api/http.ts";
import { companyPath } from "../../shared/lib/address.ts";
import { amount } from "../../shared/lib/amount.ts";
import { markReconciled, type Reconciliation } from "./portalApi.ts";

export function Reconciled({ company, accountKey, labels, found, period }: {
  company: string; accountKey: string; labels: Answer["labels"]; found: Reconciliation; period: { from: string; to: string };
}) {
  const [said, setSaid] = useState<{ text: string; bad?: boolean } | null>(null);
  const [busy, setBusy] = useState(false);
  const mark = () => {
    setBusy(true);
    markReconciled(company, accountKey, period).then(
      (answer) => setSaid({ text: answer.message }),
      (e) => { setBusy(false); setSaid({ text: e instanceof Problem ? e.message : String(e), bad: true }); },
    );
  };
  return (
    <>
      <p className="note"><strong>{labels.reconciledTitle}</strong> · <span className={`tone ${found.agreed ? "green" : "amber"}`}>{found.words}</span></p>
      {found.rows.length > 0 && (
        <div className="wrap">
          <table className="full">
            <thead>
              <tr><th>{labels.date}</th><th>{labels.counterparty}</th><th className="num">{labels.sum}</th><th>{labels.number}</th><th>{labels.whatDiffers}</th></tr>
            </thead>
            <tbody>
              {found.rows.map((r, i) => (
                <tr key={i}>
                  <td className="day">{r.day}</td><td>{r.who}</td><td className="num">{amount(r.amount)}</td>
                  <td>{r.number !== null && <a className="link" href={companyPath(company, `doc/${r.number}`)}>{r.number}</a>}</td>
                  <td className="tone amber">{r.state}</td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      )}
      {said ? <p className={said.bad ? "note tone red" : "note"} role={said.bad ? "alert" : "status"}>{said.text}</p>
        : found.marked ? <p className="note">{labels.reconciledAlready}</p>
        : found.agreed && <p className="note"><button type="button" className="add" disabled={busy} onClick={mark}>{labels.markReconciled}</button></p>}
    </>
  );
}
