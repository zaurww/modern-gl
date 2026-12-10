/** «ƏDV depozit с портала» (D112, D115, D272): the period to load (from the day after the
 * last loaded); «Загрузить с портала» — the server reads the portal (signing in by the
 * program's own window when needed, D273) and says what each operation becomes — nothing
 * written; a tick leaves one out; «Провести» (or «Создать черновики») writes the ticked.
 * The server decides everything; the browser never sees the portal's sign-in. */
import { useState } from "react";
import { Problem } from "../../shared/api/http.ts";
import { companyPath } from "../../shared/lib/address.ts";
import { bindPortal, checkPortal, loadPortal, signInPortal, type PortalAnswer, type PortalPage } from "./api.ts";
import { Rows } from "./ImportRows.tsx";

const takenOf = (seen: PortalAnswer) => seen.rows.filter((r) => r.ticked).map((r) => r.reference);

export function BankPortal({ data }: { data: PortalPage }) {
  const { labels, company, account } = data;
  const [period, setPeriod] = useState(data.period);
  const [seen, setSeen] = useState<PortalAnswer | null>(null);
  const [question, setQuestion] = useState<{ ask: string; tin: string } | null>(null);
  const [busy, setBusy] = useState("");
  const [problem, setProblem] = useState("");

  /** Signed in first (the program's window, when no sign-in lives), then the server reads
   * the portal. */
  const ask = async (write: boolean, take: string[] | null, post = true) => {
    setBusy(labels.portalWaits);
    try {
      const signed = await signInPortal(company, account.key);
      if (signed.ask) {
        setQuestion({ ask: signed.ask, tin: signed.askTin ?? "" });
        setBusy("");
        return;
      }
      const body = { ...period, take };
      setSeen(write ? await loadPortal(company, account.key, { ...body, post })
        : await checkPortal(company, account.key, body, new AbortController().signal));
      setProblem("");
    } catch (e) {
      setProblem(e instanceof Problem ? e.message : String(e));
    }
    setBusy("");
  };

  /** «Да» — the portal's firm is this company: remember its VÖEN, then read the portal. */
  const bind = async (tin: string) => {
    setBusy(labels.portalWaits);
    try {
      await bindPortal(company, account.key, tin);
      setQuestion(null);
      await ask(false, null);
    } catch (e) {
      setProblem(e instanceof Problem ? e.message : String(e));
      setBusy("");
    }
  };

  if (question) {
    const { tin } = question;
    return (
      <>
        {question.ask.split("\n\n").map((text) => <p key={text} className="note">{text}</p>)}
        <div className="bar">
          <span className="grow" />
          <button type="button" className="plain" disabled={Boolean(busy)} onClick={() => setQuestion(null)}>{labels.no}</button>
          <button type="button" className="primary" disabled={Boolean(busy)} onClick={() => void bind(tin)}>{labels.yes}</button>
        </div>
        {problem && <p className="note tone red" role="alert">{problem}</p>}
      </>
    );
  }
  const written = Boolean(seen?.written);
  const fixed = Boolean(busy) || seen !== null;
  return (
    <>
      <div className="bar">
        <span className="grow">
          <input type="date" aria-label={labels.period} value={period.from} disabled={fixed}
            onChange={(e) => setPeriod({ ...period, from: e.target.value })} />
          {" – "}
          <input type="date" aria-label={labels.period} value={period.to} disabled={fixed}
            onChange={(e) => setPeriod({ ...period, to: e.target.value })} />
          {busy && <span className="where"> {busy}</span>}
        </span>
        {written ? (
          <a className="primary" href={companyPath(company, `bank/${account.key}`)}>{labels.done}</a>
        ) : seen ? (
          <>
            <button type="button" className="plain" disabled={Boolean(busy) || !seen.canWrite}
              onClick={() => void ask(true, takenOf(seen), false)}>{labels.makeDrafts}</button>
            <button type="button" className="primary" disabled={Boolean(busy) || !seen.canWrite}
              onClick={() => void ask(true, takenOf(seen))}>{labels.post}</button>
          </>
        ) : (
          <button type="button" className="primary" disabled={Boolean(busy)} onClick={() => void ask(false, null)}>
            {labels.loadPortal}
          </button>
        )}
      </div>
      {problem && <p className="note tone red" role="alert">{problem}</p>}
      <p className={!seen && data.again ? "note tone amber" : "note"}>{seen ? seen.loaded : data.loaded}</p>
      {!seen && data.again && <p className="note tone amber">{labels.loadAgain}</p>}
      {(seen ? seen.changes : data.changes).map((text) => <p key={text} className="note tone amber">{text}</p>)}
      {seen && (
        <>
          <p className="note">{seen.summary}</p>
          {seen.rows.length > 0 && (
            <Rows rows={seen.rows} labels={labels} company={company} disabled={Boolean(busy)}
              onTick={(reference, on) => {
                const taken = takenOf(seen).filter((r) => r !== reference);
                void ask(false, on ? [...taken, reference] : taken);
              }} />
          )}
          <p className={seen.differs ? "note tone amber" : "note"}>{seen.balances}</p>
        </>
      )}
    </>
  );
}
