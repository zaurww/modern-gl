/** «⋯ → Удалить загруженное за период…» of an account's statements: a statement loaded
 * wrong goes at once, to be loaded again. Asks first, in the panel of «⋯»; the answer
 * says how many lines went, and the page reads them again. */
import { useState } from "react";
import { Problem } from "../../shared/api/http.ts";
import { describe } from "../../shared/lib/period.ts";
import { More } from "../../shared/ui/More.tsx";
import { removeLoaded, type BankStatements } from "./api.ts";

function Ask({ data, close }: { data: BankStatements; close: () => void }) {
  const { labels, company, account, period } = data;
  const [busy, setBusy] = useState(false);
  const [problem, setProblem] = useState("");
  const [done, setDone] = useState("");
  const when = describe(period, data.calendar.months, labels.quarterLong);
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
    setBusy(true);
    removeLoaded(company, account.key, { from: period.from, to: period.to }).then(
      (answer) => setDone(answer.message),
      (e) => {
        setBusy(false);
        setProblem(e instanceof Problem ? e.message : String(e));
      },
    );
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
