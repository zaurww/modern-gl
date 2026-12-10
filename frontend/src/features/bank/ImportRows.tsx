/** The lines loaded from outside — a bank's files (D269), the portal's ƏDV deposit (D272):
 * the date, who, the money, what each becomes, its state (a link to the document once
 * written); a tick leaves a line out. */
import type { Answer } from "../../shared/api/answer.ts";
import { amount } from "../../shared/lib/amount.ts";
import { companyPath } from "../../shared/lib/address.ts";
import type { FileRow } from "./api.ts";
import { day } from "../../shared/lib/day.ts";

type Labels = Answer["labels"];

type RowsProps = {
  rows: FileRow[];
  labels: Labels;
  company: string;
  disabled: boolean;
  onTick: (reference: string, on: boolean) => void;
};

export function Rows({ rows, labels, company, disabled, onTick }: RowsProps) {
  return (
    <div className="wrap">
      <table className="full list">
        <thead>
          <tr>
            <th /><th>{labels.date}</th><th>{labels.counterparty}</th><th>{labels.vat}</th>
            <th className="num">{labels.moneyIn}</th><th className="num">{labels.moneyOut}</th>
            <th>{labels.becomes}</th><th>{labels.state}</th>
          </tr>
        </thead>
        <tbody>
          {rows.map((r, i) => (
            <tr key={`${r.reference}-${i}`} className={r.tone === "muted" ? "done" : ""}>
              <td className="tick">
                {r.ticked !== null && (
                  <input type="checkbox" checked={r.ticked} disabled={disabled}
                    onChange={(e) => onTick(r.reference, e.target.checked)} />
                )}
              </td>
              <td className="day">{day(r.date)}</td>
              <td className="grow">{r.name}</td>
              <td className="where">{r.tin}</td>
              <td className="num">{amount(r.in)}</td>
              <td className="num">{amount(r.out)}</td>
              <td>{r.becomes}</td>
              <td className={r.tone && r.tone !== "muted" ? `state tone ${r.tone}` : "state"}>
                {r.number !== null ? <a className="link" href={companyPath(company, `doc/${r.number}`)}>{r.state}</a> : r.state}
              </td>
            </tr>
          ))}
        </tbody>
      </table>
    </div>
  );
}
