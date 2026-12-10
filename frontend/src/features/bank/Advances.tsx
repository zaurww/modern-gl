/** «⋯ → Зачесть авансы…» of a statement (D78): what was paid ahead to a counterparty (or by
 * it) set against its e-qaimə that came later, oldest first. The day is the statement's;
 * a counterparty chosen shows what would be offset — «Зачесть» does it, and the payments
 * stay as they were. Asked in the panel of «⋯». */
import { useEffect, useState } from "react";
import { Problem } from "../../shared/api/http.ts";
import { amount } from "../../shared/lib/amount.ts";
import { More } from "../../shared/ui/More.tsx";
import { Picker } from "../../shared/ui/Picker.tsx";
import { checkAdvances, offsetAdvances, type AdvancePlan } from "./advancesApi.ts";
import { lineValues, type LineValue, type OneStatement } from "./api.ts";

function Offset({ data, close }: { data: OneStatement; close: () => void }) {
  const { labels, company } = data;
  const kind = data.entry?.counterpartyKind ?? null;
  const [date, setDate] = useState(data.statement.to);
  const [who, setWho] = useState<LineValue | null>(null);
  const [plan, setPlan] = useState<AdvancePlan | null>(null);
  const [problem, setProblem] = useState("");
  const [busy, setBusy] = useState(false);
  const [done, setDone] = useState("");
  const failed = (e: unknown) => setProblem(e instanceof Problem ? e.message : String(e));
  useEffect(() => {
    setPlan(null);
    setProblem("");
    if (!who || !date) return;
    const request = new AbortController();
    checkAdvances(company, { counterparty: who.id, date }, request.signal).then(setPlan, (e) => request.signal.aborted || failed(e));
    return () => request.abort();
  }, [who, date]);
  useEffect(() => {
    // the plan came with something to offset: Enter does it
    if (plan?.can) document.querySelector<HTMLElement>(".more [data-apply]")?.focus();
  }, [plan]);
  if (kind === null) return null;
  if (done) {
    return (
      <div className="ask">
        <p>{done}</p>
        <div className="buttons">
          <button type="button" className="primary" autoFocus onClick={() => location.reload()}>{labels.done}</button>
        </div>
      </div>
    );
  }
  const go = () => {
    if (!who || !plan?.can) return;
    setBusy(true);
    offsetAdvances(company, { counterparty: who.id, date }).then((answer) => setDone(answer.message), (e) => (setBusy(false), failed(e)));
  };
  return (
    <form className="ask" onSubmit={(e) => (e.preventDefault(), go())}>
      <input type="date" value={date} aria-label={labels.date} onChange={(e) => setDate(e.target.value)} />
      <Picker<LineValue> value={who} shown={(v) => v.label} label={labels.counterparty} placeholder={labels.counterparty}
        nothing={labels.noMatches} load={(q, signal) => lineValues(company, kind, q, signal)} onPick={setWho}
        onDone={() => undefined} />
      {plan && plan.offsets.length === 0 && <p className="hint">{labels.noAdvances}</p>}
      {plan?.offsets.map((o) => (
        <div key={o.account} className="plan">
          <p>
            {labels.advanceLine.replace("{account}", o.account).replace("{amount}", amount(o.amount))}
            {o.parts.length === 0 && <span className="hint"> — {labels.noUnpaid}</span>}
          </p>
          {o.parts.map((p) => <p key={p.invoice} className="part"><span>{p.invoice}</span><span>{amount(p.amount)}</span></p>)}
        </div>
      ))}
      {problem && <p className="check bad" role="alert">{problem}</p>}
      <div className="buttons">
        <button type="button" className="plain" onClick={close}>{labels.cancel}</button>
        <button type="submit" className="primary" data-apply disabled={busy || !plan?.can}>{labels.offset}</button>
      </div>
    </form>
  );
}

/** «⋯» of a statement: the advances, and — a bank's statement — the line typed by hand. */
export function StatementMenu({ data, onHandLine }: { data: OneStatement; onHandLine?: () => void }) {
  if (!data.writable || !data.entry) return null;
  const { labels } = data;
  return (
    <More label={labels.more}
      items={[
        { label: labels.offsetAdvances, ask: (close) => <Offset data={data} close={close} /> },
        ...(onHandLine ? [{ label: labels.handLine, run: onHandLine }] : []),
      ]} />
  );
}
