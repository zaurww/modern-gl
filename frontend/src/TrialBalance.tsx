/** «Оборотно-сальдовая ведомость»: the table of `answers.trial_balance` (D127). */
import { amount } from "./amount.ts";
import { companyPath } from "./address.ts";
import type { Row, Sums, TrialBalance as Data } from "./api.ts";

const PARTS = ["opening", "turnover", "closing"] as const;

function Pairs({ sums }: { sums: Sums }) {
  return PARTS.flatMap((part) => [
    <td key={`${part}-d`} className="num">{amount(sums[part].debit)}</td>,
    <td key={`${part}-c`} className="num">{amount(sums[part].credit)}</td>,
  ]);
}

function Line({ data, row }: { data: Data; row: Row }) {
  const label = [row.code, row.name].filter(Boolean).join(" ");
  const card = companyPath(data.company, "card", { account: row.code, ...data.period });
  return (
    <tr className={row.group ? "group" : row.depth ? "sub" : ""}>
      <td style={{ paddingLeft: 10 + row.depth * 14 }}>{row.code ? <a href={card}>{label}</a> : label}</td>
      <Pairs sums={row} />
    </tr>
  );
}

export function TrialBalanceTable({ data }: { data: Data }) {
  const { labels, total } = data;
  if (!data.rows.length) return <p className="empty">{labels.nothing}</p>;
  const balanced = total.closing.debit === total.closing.credit;
  return (
    <>
      <p className={balanced ? "check ok" : "check bad"}>{balanced ? labels.balanced : labels.unbalanced}</p>
      <div className="wrap">
        <table>
          <thead>
            <tr>
              <th rowSpan={2}>{labels.account}</th>
              {[labels.opening, labels.turnover, labels.closing].map((name) => (
                <th key={name} className="group" colSpan={2}>{name}</th>
              ))}
            </tr>
            <tr>
              {PARTS.flatMap((part) => [
                <th key={`${part}-d`} className="num">{labels.debit}</th>,
                <th key={`${part}-c`} className="num">{labels.credit}</th>,
              ])}
            </tr>
          </thead>
          <tbody>
            {data.rows.map((row, i) => <Line key={`${row.code}-${i}`} data={data} row={row} />)}
            <tr className="total">
              <td>{labels.total}</td>
              <Pairs sums={total} />
            </tr>
          </tbody>
        </table>
      </div>
    </>
  );
}
