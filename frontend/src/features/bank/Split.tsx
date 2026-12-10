/** A line of the bank split into parts (D283), opened under the line: 1 000.00 came —
 * 600.00 for one e-qaimə, 400.00 for another; the debt and an advance; two things of one
 * payment. Each part — the account, its analytics, the e-qaimə, the amount, what it pays.
 * A newcomer makes one amount smaller and the rest becomes the next part; the words under
 * the parts say what is left, and «Сохранить» waits until the parts fit the bank's amount.
 * The same editor splits a posted line of a statement (`Split`) and a line of a file being
 * loaded (`ImportRows`). The server keeps the rules (`application.bank.split`). */
import { useEffect, useState } from "react";
import type { Answer } from "../../shared/api/answer.ts";
import { Problem } from "../../shared/api/http.ts";
import { amount as shownAmount } from "../../shared/lib/amount.ts";
import { fromMinor } from "../../shared/lib/money.ts";
import { Picker } from "../../shared/ui/Picker.tsx";
import {
  lineAccounts, lineInvoices, lineValues, type LineAccount, type LineInvoice, type LineValue, type OneStatement,
} from "./api.ts";
import { lineParts, splitLine, type LineParts, type SplitPart } from "./splitApi.ts";
import { balanced, left } from "./splitModel.ts";

type Props = { data: OneStatement; number: number; onClose: () => void; onSaved: () => void };

const label = (item: { label: string }) => item.label;
const money = (minor: number) => `${shownAmount(fromMinor(Math.abs(minor)))} ₼`;

/** A posted line of a statement split: its parts asked, the split saved. */
export function Split({ data, number, onClose, onSaved }: Props) {
  const [line, setLine] = useState<LineParts | null>(null);
  const [error, setError] = useState("");
  useEffect(() => {
    lineParts(data.company, data.account.key, number).then(
      setLine, (e) => setError(e instanceof Problem ? e.message : String(e)));
  }, [data.company, data.account.key, number]);
  if (!line) return <p className={error ? "note tone red" : "note"}>{error}</p>;
  return (
    <PartsEditor labels={data.labels} company={data.company} accountKey={data.account.key} line={line} number={number}
      onClose={onClose}
      onSave={async (parts) => { await splitLine(data.company, data.account.key, number, parts); onSaved(); }} />
  );
}

type EditorProps = {
  labels: Answer["labels"];
  company: string;
  accountKey: string;
  line: Omit<LineParts, "number">;
  number?: number; // a line in the books: its own money does not pay the e-qaimə offered
  start?: SplitPart[]; // the parts to begin with (else the line's)
  undo?: () => void; // «Как было»: the split taken back (a file being loaded)
  onSave: (parts: SplitPart[]) => Promise<void>;
  onClose: () => void;
};

export function PartsEditor({ labels, company, accountKey: key, line, number, start, undo, onSave, onClose }: EditorProps) {
  const [parts, setParts] = useState<SplitPart[]>(start ?? line.parts);
  const [error, setError] = useState("");
  const [busy, setBusy] = useState(false);
  const [changed, setChanged] = useState(Boolean(start)); // nothing changed — nothing to save

  const rest = left(parts, line.total);
  const edit = (how: (was: SplitPart[]) => SplitPart[]) => {
    setParts(how);
    setChanged(true);
  };
  const change = (i: number, next: Partial<SplitPart>) =>
    edit((was) => was.map((p, n) => (n === i ? { ...p, ...next } : p)));
  const settle = (i: number) => setParts((was) => balanced(was, line.total, i));
  const remove = (i: number) => edit((was) => was.filter((_, n) => n !== i));
  const add = () => edit((was) => [...was, {
    account: was.at(-1)?.account ?? null, analytics: null, invoice: "", amount: rest && rest > 0 ? fromMinor(rest) : "", memo: "",
  }]);
  const save = async () => {
    setBusy(true);
    try {
      await onSave(parts);
    } catch (e) {
      setError(e instanceof Problem ? e.message : String(e));
      setBusy(false);
    }
  };
  const words = rest === null ? labels.enterAmount
    : rest > 0 ? labels.splitLeft.replace("{x}", money(rest))
    : rest < 0 ? labels.splitOver.replace("{x}", money(rest)) : `${labels.splitFits}  ✓`;
  const tone = rest === 0 ? "green" : rest !== null && rest < 0 ? "red" : "amber";
  const who = line.counterparty;

  return (
    <div className="split" onKeyDown={(e) => e.key === "Escape" && onClose()}>
      <p className="split-head">
        <strong>{labels.splitTitle}</strong>
        <span className="hint"> · {shownAmount(line.total)} ₼{who ? ` · ${who.label}` : ""}</span>
      </p>
      <table className="full sheet">
        <tbody>
          {parts.map((p, i) => (
            <tr key={i}>
              <td className="n">{i + 1}</td>
              <td>
                <Picker<LineAccount> value={p.account} shown={label} detail={(a) => a.group} label={labels.account}
                  placeholder={labels.lineAccount} nothing={labels.noMatches}
                  load={(q, signal) => lineAccounts(company, key, q, signal)}
                  onPick={(account) => change(i, { account, analytics: null, invoice: "" })} onDone={() => {}} />
              </td>
              <td>
                {p.account?.analytics && (
                  <Picker<LineValue> value={p.analytics} shown={label} label={p.account.analytics.name}
                    placeholder={p.account.analytics.name} nothing={labels.noMatches}
                    load={(q, signal) => lineValues(company, p.account!.analytics!.kind, q, signal)}
                    onPick={(analytics) => change(i, { analytics })} onDone={() => {}} />
                )}
              </td>
              <td className="inv">
                {p.account?.invoice && who && (
                  <Picker<LineInvoice> value={p.invoice ? { id: 0, label: p.invoice, date: "", amount: "" } : null}
                    shown={label} label={labels.invoice} placeholder={labels.invoice} nothing={labels.noMatches}
                    detail={(x) => `${x.date} · ${x.amount}`}
                    load={(q, signal) => lineInvoices(company, key, {
                      counterparty: String(who.id), account: String(p.account!.account), date: line.date, ...(number ? { number: String(number) } : {}), q,
                    }, signal)}
                    onPick={(x) => change(i, { invoice: x?.label ?? "" })} onDone={() => {}} />
                )}
              </td>
              <td>
                <input className="num" value={p.amount} aria-label={labels.sum} placeholder={labels.sum}
                  onChange={(e) => change(i, { amount: e.target.value })} onBlur={() => settle(i)}
                  onKeyDown={(e) => e.key === "Enter" && (e.preventDefault(), settle(i))} />
              </td>
              <td className="memo">
                <input value={p.memo} aria-label={labels.partMemo} placeholder={labels.partMemo}
                  onChange={(e) => change(i, { memo: e.target.value })} />
              </td>
              <td className="n">
                {parts.length > 1 && (
                  <button type="button" className="remove" title={labels.removePart} aria-label={labels.removePart}
                    onClick={() => remove(i)}>×</button>
                )}
              </td>
            </tr>
          ))}
        </tbody>
      </table>
      <div className="bar split-foot">
        <button type="button" className="add" onClick={add}>{labels.addPart}</button>
        <span className={`grow tone ${tone}`} role="status">{changed || rest !== 0 ? words : ""}</span>
        {undo && <button type="button" className="plain" onClick={undo}>{labels.splitUndo}</button>}
        <button type="button" className="plain" onClick={onClose}>{labels.cancel}</button>
        <button type="button" className="primary" disabled={busy || !changed || rest !== 0} onClick={() => void save()}>
          {labels.save}
        </button>
      </div>
      {(error || parts.length === 1) && (
        <p className={error ? "note tone red" : "note"} role={error ? "alert" : undefined}>
          {error || labels.splitHint}
        </p>
      )}
    </div>
  );
}
