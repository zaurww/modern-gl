/** A statement's line split into parts (D283), opened under the line: 1 000.00
 * came — 600.00 for one e-qaimə, 400.00 for another; the debt and an advance; two things of
 * one payment. Each part — the account, its analytics, the e-qaimə, the amount, what it
 * pays. A newcomer makes one amount smaller and the rest becomes the next part; the words
 * under the parts say what is left, and «Сохранить» waits until the parts fit the bank's
 * amount. The server keeps the rules (`application.bank.split`). */
import { useEffect, useState } from "react";
import { Problem } from "../../shared/api/http.ts";
import { amount as shownAmount } from "../../shared/lib/amount.ts";
import { fromMinor } from "../../shared/lib/money.ts";
import { Picker } from "../../shared/ui/Picker.tsx";
import {
  lineAccounts, lineInvoices, lineParts, lineValues, splitLine,
  type LineAccount, type LineInvoice, type LineParts, type LineValue, type OneStatement, type SplitPart,
} from "./api.ts";
import { balanced, left } from "./splitModel.ts";

type Props = { data: OneStatement; number: number; onClose: () => void; onSaved: () => void };

const label = (item: { label: string }) => item.label;
const money = (minor: number) => `${shownAmount(fromMinor(Math.abs(minor)))} ₼`;

export function Split({ data, number, onClose, onSaved }: Props) {
  const { labels, company } = data;
  const key = data.account.key;
  const [line, setLine] = useState<LineParts | null>(null);
  const [parts, setParts] = useState<SplitPart[]>([]);
  const [error, setError] = useState("");
  const [busy, setBusy] = useState(false);
  const [changed, setChanged] = useState(false); // nothing changed — nothing to save

  useEffect(() => {
    lineParts(company, key, number).then(
      (got) => { setLine(got); setParts(got.parts); },
      (e) => setError(e instanceof Problem ? e.message : String(e)),
    );
  }, [company, key, number]);

  if (!line) return <p className={error ? "note tone red" : "note"}>{error}</p>;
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
      await splitLine(company, key, number, parts);
      onSaved();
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
                      counterparty: String(who.id), account: String(p.account!.account), date: line.date, number: String(number), q,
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
