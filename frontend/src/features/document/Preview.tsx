/** F7: the postings the form would make, as the server would post them. */
import type { Labels } from "../../shared/api/answer.ts";
import { amount } from "../../shared/lib/amount.ts";
import type { PreviewPosting, PreviewSide } from "./api.ts";

const side = (s: PreviewSide) => [s.account, ...s.subconto].join(" · ");

export function Preview({ postings, labels }: { postings: PreviewPosting[]; labels: Labels }) {
  return (
    <section className="preview" aria-label={labels.preview}>
      <h2>{labels.preview}</h2>
      <table className="full">
        <thead>
          <tr>
            <th>{labels.debitFull}</th><th>{labels.creditFull}</th><th>{labels.memo}</th>
            <th className="num">{labels.sum}</th>
          </tr>
        </thead>
        <tbody>
          {postings.map((p, i) => (
            <tr key={i}>
              <td title={p.debit.name}>{side(p.debit)}</td>
              <td title={p.credit.name}>{side(p.credit)}</td>
              <td>{p.memo}</td>
              <td className="num">{amount(p.amount)}</td>
            </tr>
          ))}
        </tbody>
      </table>
    </section>
  );
}
