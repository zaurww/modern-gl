/** The lines loaded from outside — a bank's files (D269), the portal's ƏDV deposit (D272):
 * the date, who (the VÖEN beside the name), the money, what each becomes, its state (a link
 * to the document once written); a tick leaves a line out. With `accounts` (the portal's
 * deposit, D282) what a line becomes is said apart: its kind — chosen, the account follows
 * it — the account in grey (another one: a button), its e-qaimə under it; both choices hold for
 * every line of that counterparty. Nothing to choose from stays empty (2026-12-10): no
 * kind — «выберите вид», no account — «Выбрать счёт…». */
import { Fragment, useState } from "react";
import type { Answer } from "../../shared/api/answer.ts";
import { Picker } from "../../shared/ui/Picker.tsx";
import { amount } from "../../shared/lib/amount.ts";
import { companyPath } from "../../shared/lib/address.ts";
import type { FileRow, LineAccount } from "./api.ts";
import type { SplitPart } from "./splitApi.ts";
import { PartsEditor } from "./Split.tsx";
import { day } from "../../shared/lib/day.ts";

type Labels = Answer["labels"];

/** The value of «+ new kind» in a line's list of kinds. */
export const NEW_KIND = "new";

type RowsProps = {
  rows: FileRow[];
  labels: Labels;
  company: string;
  disabled: boolean;
  onTick: (reference: string, on: boolean) => void;
  /** The tick in the heading: all the lines that can be ticked, or none (2026-12-10: one
   * line out of many could be left only by unticking the rest one by one). */
  onTickAll: (on: boolean) => void;
  /** A line lacks the company's own account (a transfer): its state offers to make it. */
  onOwnAccount?: (row: FileRow) => void;
  /** Another account for the counterparty: the accounts offered, the one taken. */
  accounts?: {
    load: (q: string, signal: AbortSignal) => Promise<LineAccount[]>;
    onPick: (party: string, account: number) => void;
    onKind: (party: string, kind: string) => void;
  };
  /** A line split into parts before it is loaded (D283); null — as the import makes it. */
  onSplit?: (reference: string, parts: SplitPart[] | null) => void;
};

const shown = (a: LineAccount) => a.label;

export function Rows({ rows, labels, company, disabled, onTick, onTickAll, onOwnAccount, accounts, onSplit }: RowsProps) {
  const [splitting, setSplitting] = useState<string | null>(null); // the line whose parts are open
  const width = accounts ? 8 : 7; // the columns of the table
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
  const tickable = rows.filter((r) => r.ticked !== null);
  const all = tickable.length > 0 && tickable.every((r) => r.ticked);
  const some = tickable.some((r) => r.ticked);
  const [choosing, setChoosing] = useState<string | null>(null); // the row whose account is chosen
  const becomes = (r: FileRow, key: string) => {
    if (!accounts) return r.becomes;
    if (r.party === null) return r.account || r.becomes; // the e-qaimə have a column of their own
    const party = r.party;
    if (choosing === key) {
      return (
        <Picker<LineAccount> value={null} shown={shown} detail={(a) => a.group} label={labels.account}
          placeholder={labels.lineAccount} nothing={labels.noMatches}
          load={async (q, signal) => (await accounts.load(q, signal)).filter((a) => a.bank === null)}
          onPick={(a) => {
            setChoosing(null);
            if (a) accounts.onPick(party, a.account);
          }}
          onDone={() => setChoosing(null)} />
      );
    }
    return (
      <button type="button" className={r.account ? "choice" : "add"} title={labels.changeAccount} disabled={disabled}
        onClick={() => setChoosing(key)}>{r.account || labels.chooseLineAccount}</button>
    );
  };
  const kind = (r: FileRow) => {
    const said = r.kinds?.find((k) => k.kind === r.kind)?.label ?? "";
    if (!accounts || r.party === null || !r.kinds) return said;
    const party = r.party;
    return (
      <select className="kind" aria-label={labels.kind} title={labels.changeKind} value={r.kind ?? ""}
        disabled={disabled} onChange={(e) => accounts.onKind(party, e.target.value)}>
        {r.kind ? null : <option value="">{labels.chooseKind}</option>}
        {r.kinds.map((k) => <option key={k.kind} value={k.kind}>{k.label}</option>)}
        <option value={NEW_KIND}>{labels.newKind}</option>
      </select>
    );
  };
  return (
    <div className="wrap">
      <table className="full list rows">
        <thead>
          <tr>
            <th className="tick">
              {tickable.length > 0 && (
                <input type="checkbox" aria-label={labels.tickAll} title={labels.tickAll} checked={all}
                  ref={(box) => { if (box) box.indeterminate = some && !all; }}
                  disabled={disabled} onChange={() => onTickAll(!all)} />
              )}
            </th>
            <th>{labels.date}</th><th>{labels.counterparty}</th>
            <th className="num">{labels.moneyIn}</th><th className="num">{labels.moneyOut}</th>
            {accounts ? (
              <><th>{labels.kind}</th><th>{labels.account}</th></>
            ) : <th>{labels.becomes}</th>}
            <th>{labels.state}</th>
          </tr>
        </thead>
        <tbody>
          {rows.map((r, i) => (
            <Fragment key={`${r.reference}-${i}`}>
            <tr className={r.tone === "muted" ? "done" : ""}>
              <td className="tick">
                {r.ticked !== null && (
                  <input type="checkbox" checked={r.ticked} disabled={disabled}
                    onChange={(e) => onTick(r.reference, e.target.checked)} />
                )}
              </td>
              <td className="day">{day(r.date)}</td>
              <td className="grow" title={r.fullName}>{r.name}{r.tin && <span className="under">{r.tin}</span>}</td>
              <td className="num">{amount(r.in)}</td>
              <td className="num">{amount(r.out)}</td>
              {accounts ? (
                <>
                  <td>{kind(r)}</td>
                  <td className="where">
                    {becomes(r, `${r.reference}-${i}`)}
                    {r.invoices && <span className="under">{r.invoices}</span>}
                  </td>
                </>
              ) : <td>{becomes(r, `${r.reference}-${i}`)}{splitButton(r)}</td>}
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
