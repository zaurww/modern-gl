/** The statements of one bank account, newest first (D78): a day or a period, the balance
 * at its start and end, money in and out, how it agrees with the bank. A row opens it. */
import { amount } from "../../shared/lib/amount.ts";
import { companyPath } from "../../shared/lib/address.ts";
import { useState } from "react";
import { Problem } from "../../shared/api/http.ts";
import { recheckWaiting, type BankStatement, type BankStatements } from "./api.ts";
import { day } from "../../shared/lib/day.ts";

export const period = (s: { from: string; to: string }) => (s.from === s.to ? day(s.from) : `${day(s.from)} — ${day(s.to)}`);

export function BankStatementsTable({ data, reload }: { data: BankStatements; reload: () => void }) {
  const { labels, company, account } = data;
  const [said, setSaid] = useState<{ text: string; bad?: boolean } | null>(null);
  const [busy, setBusy] = useState(false);
  const recheck = () => {
    setBusy(true);
    recheckWaiting(company, account.key)
      .then((done) => (setSaid({ text: done.message }), reload()), (e) => setSaid({ text: e instanceof Problem ? e.message : String(e), bad: true }))
      .finally(() => setBusy(false));
  };
  if (!data.statements.length) { // an empty place says what to do
    return <p className="empty">{account.deposit ? labels.emptyDeposit : account.cash ? labels.emptyCash : labels.emptyBank}</p>;
  }
  const open = (s: BankStatement) => companyPath(company, `bank/${account.key}/statement`, { from: s.from, to: s.to });
  // every line of the period on one page: the drafts are answered there, many at once
  const all = companyPath(company, `bank/${account.key}/statement`, { from: data.period.from, to: data.period.to });
  return (
    <>
    {data.waiting && (
      <p className="note"><span className="tone amber">{data.waiting}</span>{" "}<a className="link" href={all}>{labels.allLines}</a></p>
    )}
    {data.causes.length > 0 && ( // why they wait: each cause opens its lines, to answer them at once
      <p className="note causes">
        {data.causes.map((c) => (
          <a key={c.cause} className="link" href={companyPath(company, `bank/${account.key}/statement`, { from: data.period.from, to: data.period.to, only: c.cause })}>
            {labels[`cause.${c.cause}`]} — {c.n}
          </a>
        ))}
      </p>
    )}
    {[data.came, data.lacking].filter(Boolean).map((text, i) => ( // the button — once, at what came first
      <p key={text} className="note">
        {text}{" "}
        {data.writable && i === 0 && <button type="button" className="add" disabled={busy} onClick={recheck}>{labels.recheck}</button>}
      </p>
    ))}
    {said && <p className={said.bad ? "note tone red said" : "note said"} role={said.bad ? "alert" : "status"}>{said.text}</p>}
    <div className="wrap">
      <table className="full list">
        <thead>
          <tr>
            <th>{labels.statement}</th>
            <th className="num">{labels.atStart}</th><th className="num">{labels.moneyIn}</th>
            <th className="num">{labels.moneyOut}</th><th className="num">{labels.atEnd}</th>
            <th className="num">{labels.lines}</th><th className="num">{labels.drafts}</th>
            {!account.cash && <th>{account.deposit ? labels.withPortal : labels.withBank}</th>}
          </tr>
        </thead>
        <tbody>
          {data.statements.map((s) => (
            <tr key={s.from}>
              <td className="grow"><a className="link" href={open(s)}>{period(s)}</a></td>
              <td className="num">{amount(s.opening)}</td>
              <td className="num">{amount(s.in)}</td>
              <td className="num">{amount(s.out)}</td>
              <td className="num">{amount(s.closing)}</td>
              <td className="num">{s.lines}</td>
              <td className="num">{s.drafts || ""}</td>
              {!account.cash && <td className={s.tone ? `tone ${s.tone}` : "where"}>{s.words}</td>}
            </tr>
          ))}
        </tbody>
        {data.statements.length > 1 && (
          <tfoot>
            <tr className="total">
              <td>{labels.total}</td><td />
              <td className="num">{amount(data.total.in)}</td>
              <td className="num">{amount(data.total.out)}</td><td />
              <td className="num">{data.total.lines}</td>
              <td className="num">{data.total.drafts || ""}</td>
              {!account.cash && <td />}
            </tr>
          </tfoot>
        )}
      </table>
    </div>
    </>
  );
}
