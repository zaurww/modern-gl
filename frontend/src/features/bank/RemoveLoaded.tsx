/** «⋯ → Удалить загруженное за период…» of an account's statements: a statement loaded
 * wrong goes at once, to be loaded again. Asks first, in the panel of «⋯»; the answer
 * says how many lines went — and that the opening balance stayed, with a button to take it
 * back too (D290) — and the page reads them again. */
import { useState } from "react";
import { Problem } from "../../shared/api/http.ts";
import { describe } from "../../shared/lib/period.ts";
import { More } from "../../shared/ui/More.tsx";
import { removeLoaded, removeOpening, type BankStatements, type Opening } from "./api.ts";

function Ask({ data, close }: { data: BankStatements; close: () => void }) {
  const { labels, company, account, period } = data;
  const [busy, setBusy] = useState(false);
  const [problem, setProblem] = useState("");
  const [done, setDone] = useState<{ message: string; opening?: Opening | null } | null>(null);
  const when = describe(period, data.calendar.months, labels.quarterLong);
  const failed = (e: unknown) => {
    setBusy(false);
    setProblem(e instanceof Problem ? e.message : String(e));
  };
  const openingToo = () => {
    setBusy(true);
    removeOpening(company, account.key).then((answer) => (setBusy(false), setProblem(""), setDone(answer)), failed);
  };
  if (done) {
    return (
      <div className="ask">
        <p>{done.message}</p>
        {done.opening && <p>{done.opening.text}</p>}
        {problem && <p className="check bad" role="alert">{problem}</p>}
        <div className="buttons">
          {done.opening && <button type="button" className="danger" disabled={busy} onClick={openingToo}>{done.opening.button}</button>}
          <button type="button" className="primary" autoFocus onClick={() => location.reload()}>{labels.done}</button>
        </div>
      </div>
    );
  }
  const go = () => {
    setBusy(true);
    removeLoaded(company, account.key, { from: period.from, to: period.to }).then(
      (answer) => (setBusy(false), setDone(answer)), failed);
  };
  return (
    <form className="ask" onSubmit={(e) => (e.preventDefault(), go())}>
      <p>{labels.removeLoadedAsk.replace("{period}", when)}</p>
      {problem && <p className="check bad" role="alert">{problem}</p>}
      <div className="buttons">
        <button type="button" className="plain" onClick={close}>{labels.cancel}</button>
        <button type="submit" className="danger" disabled={busy} autoFocus>{labels.delete}</button>
      </div>
    </form>
  );
}

export function AccountMenu({ data, onDetails }: { data: BankStatements; onDetails: () => void }) {
  const { labels } = data;
  if (!data.writable || data.account.cash) return null;
  return (
    <More label={labels.more}
      items={[
        ...(data.details ? [{ label: labels.accountDetails, run: onDetails }] : []),
        { label: labels.removeLoaded, ask: (close: () => void) => <Ask data={data} close={close} /> },
      ]} />
  );
}
