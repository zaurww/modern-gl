/** The lines loaded from outside — a bank's files (D269), the portal's ƏDV deposit (D272):
 * the date, who (the VÖEN beside the name), the money, what each becomes, its state (a link
 * to the document once written); a tick leaves a line out. The portal's are looked
 * through before by counterparty (`Review`, D290); here they are only shown. */
import { Fragment, useState } from "react";
import type { Answer } from "../../shared/api/answer.ts";
import { amount } from "../../shared/lib/amount.ts";
import { companyPath } from "../../shared/lib/address.ts";
import type { FileRow } from "./api.ts";
import type { SplitPart } from "./splitApi.ts";
import { PartsEditor } from "./Split.tsx";
import { day } from "../../shared/lib/day.ts";

type Labels = Answer["labels"];

type RowsProps = {
  rows: FileRow[];
  labels: Labels;
  company: string;
  disabled: boolean;
  onTick?: (reference: string, on: boolean) => void; // none — the lines are only shown
  /** The tick in the heading: all the lines that can be ticked, or none (2026-12-10: one
   * line out of many could be left only by unticking the rest one by one). */
  onTickAll?: (on: boolean) => void;
  /** A line lacks the company's own account (a transfer): its state offers to make it. */
  onOwnAccount?: (row: FileRow) => void;
  /** A line split into parts before it is loaded (D283); null — as the import makes it. */
  onSplit?: (reference: string, parts: SplitPart[] | null) => void;
};

export function Rows({ rows, labels, company, disabled, onTick, onTickAll, onOwnAccount, onSplit }: RowsProps) {
  const [splitting, setSplitting] = useState<string | null>(null); // the line whose parts are open
  const width = 7; // the columns of the table
  const splitButton = (r: FileRow) => onSplit && r.split && splitting !== r.reference && (
    <>{" "}<button type="button" className="add hover" disabled={disabled} onClick={() => setSplitting(r.reference)}>{labels.split}</button></>
  );
  /** Under a new line: the split offered, or the parts open. */
  const under = (r: FileRow) => {
    if (!onSplit || !r.split) return null;
    if (splitting === r.reference) {
      return (
        <tr className="open">
          <td colSpan={width}>
            <PartsEditor labels={labels} company={company} accountKey={r.split.key} line={r.split}
              undo={r.splitBy ? () => { setSplitting(null); onSplit(r.reference, null); } : undefined}
              onClose={() => setSplitting(null)}
              onSave={async (parts) => { setSplitting(null); onSplit(r.reference, parts); }} />
          </td>
        </tr>
      );
    }
    if (!r.offer || r.splitBy) return null;
    const offer = r.offer;
    return (
      <tr className="offer">
        <td />
        <td colSpan={width - 1}>
          <span className="hint">{offer.text}</span>{" "}
          <button type="button" className="add" disabled={disabled} onClick={() => onSplit(r.reference, offer.parts)}>
            {labels.takeOffer}
          </button>
        </td>
      </tr>
    );
  };
  const tickable = rows.filter((r) => onTick && r.ticked !== null);
  const all = tickable.length > 0 && tickable.every((r) => r.ticked);
  const some = tickable.some((r) => r.ticked);
  return (
    <div className="wrap">
      <table className="full list rows">
        <thead>
          <tr>
            <th className="tick">
              {tickable.length > 0 && (
                <input type="checkbox" aria-label={labels.tickAll} title={labels.tickAll} checked={all}
                  ref={(box) => { if (box) box.indeterminate = some && !all; }}
                  disabled={disabled} onChange={() => onTickAll?.(!all)} />
              )}
            </th>
            <th>{labels.date}</th><th>{labels.counterparty}</th>
            <th className="num">{labels.moneyIn}</th><th className="num">{labels.moneyOut}</th>
            <th>{labels.becomes}</th>
            <th>{labels.state}</th>
          </tr>
        </thead>
        <tbody>
          {rows.map((r, i) => (
            <Fragment key={`${r.reference}-${i}`}>
            <tr className={r.tone === "muted" ? "done" : ""}>
              <td className="tick">
                {onTick && r.ticked !== null && (
                  <input type="checkbox" checked={r.ticked} disabled={disabled}
                    onChange={(e) => onTick(r.reference, e.target.checked)} />
                )}
              </td>
              <td className="day">{day(r.date)}</td>
              <td className="grow" title={r.fullName}>{r.name}{r.tin && <span className="under">{r.tin}</span>}</td>
              <td className="num">{amount(r.in)}</td>
              <td className="num">{amount(r.out)}</td>
              <td>{r.becomes}{splitButton(r)}</td>
              <td className={r.tone && r.tone !== "muted" ? `state tone ${r.tone}` : "state quiet"}>
                {r.number !== null ? <a className="link" href={companyPath(company, `doc/${r.number}`)}>{r.state}</a>
                  : r.ownIban && onOwnAccount ? (
                    <>
                      <button type="button" className="choice" title={labels.makeOwn} disabled={disabled}
                        onClick={() => onOwnAccount(r)}>{r.state}</button>
                      {" "}
                      <button type="button" className="add" title={labels.makeOwn} disabled={disabled}
                        onClick={() => onOwnAccount(r)}>{labels.makeOwnShort}</button>
                    </>
                  ) : r.state}
              </td>
            </tr>
            {under(r)}
            </Fragment>
          ))}
        </tbody>
      </table>
    </div>
  );
}
