/** «Документ №»: its postings, Дт / Кт with the subconto (`answers.document`). */
import { amount } from "../../shared/lib/amount.ts";
import type { Document, Side } from "./api.ts";

const side = (s: Side) => [s.account, ...s.subconto].join(" · ");

export function DocumentTable({ data }: { data: Document }) {
  const { labels, document } = data;
  return (
    <div className="wrap">
      <table className="full">
        <thead>
          <tr>
            {[labels.debitFull, labels.creditFull, labels.memo].map((name) => <th key={name}>{name}</th>)}
            <th className="num">{labels.sum}</th>
          </tr>
        </thead>
        <tbody>
          {document.postings.map((p, i) => (
            <tr key={i}>
              <td>{side(p.debit)}</td>
              <td>{side(p.credit)}</td>
              <td>{p.memo}</td>
              <td className="num">{amount(p.amount)}</td>
            </tr>
          ))}
        </tbody>
      </table>
    </div>
  );
}
