/** One line of a statement corrected where it stands (F2), opened under the line: its day,
 * counterparty, amount and text. What the bank said stays (D243): the amount of a line
 * loaded from the bank is shown and not typed over; of a line in several parts — changed
 * in «Разделить». Enter saves, Esc closes. The server keeps the rules. */
import { useEffect, useRef, useState } from "react";
import { Problem } from "../../shared/api/http.ts";
import { amount as shownAmount } from "../../shared/lib/amount.ts";
import { Picker } from "../../shared/ui/Picker.tsx";
import { changeLine, lineFact, lineValues, newCounterparty, type LineFact, type LineValue, type OneStatement } from "./api.ts";

type Props = { data: OneStatement; number: number; onClose: () => void; onSaved: (message: string) => void };

const label = (item: { label: string }) => item.label;

export function LineEdit({ data, number, onClose, onSaved }: Props) {
  const { labels, company, statement: s } = data;
  const key = data.account.key;
  const kind = data.entry?.counterpartyKind ?? null;
  const box = useRef<HTMLDivElement>(null);
  const [line, setLine] = useState<LineFact | null>(null);
  const [error, setError] = useState("");
  const [busy, setBusy] = useState(false);
  useEffect(() => {
    lineFact(company, key, number).then(setLine, (e) => setError(e instanceof Problem ? e.message : String(e)));
  }, [company, key, number]);
  const ready = line !== null;
  useEffect(() => { // the text is what is corrected most
    if (ready) box.current?.querySelector<HTMLInputElement>("input.memo")?.select();
  }, [ready]);
  if (!line) return <p className={error ? "note tone red" : "note"}>{error}</p>;

  const change = (next: Partial<LineFact>) => setLine({ ...line, ...next });
  const fixed = line.byBank || line.parts > 1; // the amount is not typed here
  const save = async () => {
    setBusy(true);
    try {
      const answer = await changeLine(company, key, {
        number, date: line.date, memo: line.memo, counterparty: line.counterparty?.id ?? null,
        amount: fixed ? "" : line.amount, from: s.from, to: s.to,
      });
      onSaved(answer.message);
    } catch (e) {
      setError(e instanceof Problem ? e.message : String(e));
      setBusy(false);
    }
  };
  const enter = (e: React.KeyboardEvent) => e.key === "Enter" && (e.preventDefault(), void save());
  return (
    <div className="split edit" ref={box} onKeyDown={(e) => e.key === "Escape" && onClose()}>
      <p className="split-head"><strong>{labels.editTitle.replace("{n}", String(number))}</strong></p>
      <div className="fields">
        <label>{labels.date}
          <input type="date" value={line.date} onChange={(e) => change({ date: e.target.value })} onKeyDown={enter} />
        </label>
        {line.party && kind !== null && (
          <label className="grow">{labels.counterparty}
            <Picker<LineValue> value={line.counterparty} shown={label} label={labels.counterparty}
              placeholder={labels.counterparty} nothing={labels.noMatches}
              load={(q, signal) => lineValues(company, kind, q, signal)}
              onPick={(counterparty) => change({ counterparty })} onDone={() => {}}
              create={{
                offer: (name) => labels.addValue.replace("{name}", name).replace("{kind}", data.entry?.counterpartyName ?? ""),
                make: (name) => newCounterparty(company, kind, name),
              }} />
          </label>
        )}
        <label>{line.direction === "in" ? labels.moneyIn : labels.moneyOut}
          <input className="num" value={fixed ? shownAmount(line.amount) : line.amount} disabled={fixed}
            title={line.byBank ? labels.amountByBank : line.parts > 1 ? labels.amountInParts : undefined}
            onChange={(e) => change({ amount: e.target.value })} onKeyDown={enter} />
        </label>
        <label className="grow2">{labels.purpose}
          <input className="memo" value={line.memo} onChange={(e) => change({ memo: e.target.value })} onKeyDown={enter} />
        </label>
      </div>
      <div className="bar split-foot">
        <span className={error ? "grow tone red" : "grow hint"} role={error ? "alert" : undefined}>
          {error || (line.byBank ? labels.amountByBank : line.parts > 1 ? labels.amountInParts : "")}
        </span>
        <button type="button" className="plain" onClick={onClose}>{labels.cancel}</button>
        <button type="button" className="primary" disabled={busy} onClick={() => void save()}>{labels.save}</button>
      </div>
    </div>
  );
}
