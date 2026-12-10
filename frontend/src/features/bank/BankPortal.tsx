/** «ƏDV depozit с портала» (D112, D115, D272): the period to load (from the day after the
 * last loaded); «Загрузить с портала» — the server reads the portal (signing in by the
 * program's own window when needed, D273) and says what each operation becomes — nothing
 * written; a tick leaves one out — shown at once, the balances follow when the server has
 * counted them; «Провести» writes the ticked — the one button; drafts only — in «⋯».
 * The server decides everything; the browser never sees the portal's sign-in. While the
 * server reads the portal or writes, the page asks every second how far it got and counts
 * the seconds: a load that goes on is seen to go on. */
import { useEffect, useRef, useState } from "react";
import { Problem } from "../../shared/api/http.ts";
import { companyPath } from "../../shared/lib/address.ts";
import type { Answer } from "../../shared/api/answer.ts";
import { amount } from "../../shared/lib/amount.ts";
import { lineAccounts } from "./api.ts";
import { bindPortal, checkPortal, loadPortal, markReconciled, portalProgress, signInPortal, type PortalAnswer, type PortalPage, type Reconciliation } from "./portalApi.ts";
import { NEW_KIND, Rows } from "./ImportRows.tsx";
import { tickedRows } from "./tickedRows.ts";
import { NewKind } from "./NewKind.tsx";
import { More } from "../../shared/ui/More.tsx";
import { HeaderAction } from "../../shared/ui/Shell.tsx";
import { PeriodPicker } from "../../shared/ui/PeriodPicker.tsx";

const takenOf = (seen: PortalAnswer) => seen.rows.filter((r) => r.ticked).map((r) => r.reference);

/** While `on`: the server's step (the operations read so far) and the seconds gone. */
function useProgress(on: boolean, company: string, key: string, seconds: string): string {
  const [step, setStep] = useState("");
  const [gone, setGone] = useState(0);
  useEffect(() => {
    if (!on) return;
    setStep("");
    setGone(0);
    const started = Date.now();
    const timer = window.setInterval(() => {
      setGone(Math.floor((Date.now() - started) / 1000));
      portalProgress(company, key).then((p) => setStep(p.step), () => undefined);
    }, 1000);
    return () => window.clearInterval(timer);
  }, [on, company, key]);
  if (!on) return "";
  return [step, gone ? seconds.replace("{n}", String(gone)) : ""].filter(Boolean).join(" · ");
}

export function BankPortal({ data }: { data: PortalPage }) {
  const { labels, company, account } = data;
  const [period, setPeriod] = useState(data.period);
  const [seen, setSeen] = useState<PortalAnswer | null>(null);
  const [question, setQuestion] = useState<{ ask: string; tin: string } | null>(null);
  const [busy, setBusy] = useState("");
  const [problem, setProblem] = useState("");
  const [chosen, setChosen] = useState<Record<string, number>>({}); // counterparty → account
  const [kinds, setKinds] = useState<Record<string, string>>({}); // counterparty → its kind (D282)
  const [adding, setAdding] = useState<{ party: string; nature: { kind: string; label: string } } | null>(null);
  const reading = busy === labels.portalReads;
  const progress = useProgress(reading, company, account.key, labels.seconds);

  const asked = useRef(0); // the last request: an answer to an earlier one is late
  /** Signed in first (the program's window, when no sign-in lives), then the server reads
   * the portal. `quiet` — a tick: the page goes on, nothing waits; the sign-in gone
   * meanwhile — asked aloud. */
  const ask = async (write: boolean, take: string[] | null, post = true, accounts = chosen, said = kinds, quiet = false): Promise<void> => {
    const mine = ++asked.current;
    const body = { ...period, take, accounts, kinds: said };
    if (quiet) {
      try {
        const answer = await checkPortal(company, account.key, body, new AbortController().signal);
        if (mine === asked.current) setSeen(answer);
        return;
      } catch {
        if (mine !== asked.current) return;
      }
    }
    setBusy(labels.portalWaits);
    try {
      const signed = await signInPortal(company, account.key);
      if (signed.ask) {
        setQuestion({ ask: signed.ask, tin: signed.askTin ?? "" });
        setBusy("");
        return;
      }
      setBusy(labels.portalReads);
      setSeen(write ? await loadPortal(company, account.key, { ...body, post })
        : await checkPortal(company, account.key, body, new AbortController().signal));
      setProblem("");
    } catch (e) {
      setProblem(e instanceof Problem ? e.message : String(e));
    }
    setBusy("");
  };
  /** A tick shown at once; what it changes — the balances after loading — asked quietly. */
  const tick = (on: boolean, reference?: string) => {
    if (!seen) return;
    const next = tickedRows(seen, on, reference);
    setSeen(next);
    void ask(false, takenOf(next), true, chosen, kinds, true);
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
          <PeriodPicker value={period} onChange={(p) => setPeriod({ ...period, ...p })} presets={data.presets} calendar={data.calendar}
            labels={labels} disabled={fixed} />
          {busy && <span className="where" role="status"> {reading && progress ? progress : busy}</span>}
        </span>
      </div>
      <HeaderAction>
        {written ? (
          <a className="primary" href={companyPath(company, `bank/${account.key}`)}>{labels.done}</a>
        ) : seen ? (
          <>
            {seen.canWrite && !busy && (
              <More label={labels.more} items={[{ label: labels.draftsOnly, run: () => void ask(true, takenOf(seen), false) }]} />
            )}
            <button type="button" className="primary" disabled={Boolean(busy) || !seen.canWrite}
              onClick={() => void ask(true, takenOf(seen))}>{labels.post}</button>
          </>
        ) : (
          <button type="button" className="primary" disabled={Boolean(busy)} onClick={() => void ask(false, null)}>
            {labels.loadPortal}
          </button>
        )}
      </HeaderAction>
      {problem && <p className="note tone red" role="alert">{problem}</p>}
      <p className={!seen && data.again ? "note tone amber" : "note"}>{seen ? seen.loaded : data.loaded}</p>
      {!seen && data.again && <p className="note tone amber">{labels.loadAgain}</p>}
      {(seen ? seen.changes : data.changes).map((text) => <p key={text} className="note tone amber">{text}</p>)}
      {seen && (
        <>
          <p className="note">{seen.summary}</p>
          {adding && (
            <NewKind company={company} nature={adding.nature} labels={labels}
              load={(q, signal) => lineAccounts(company, account.key, q, signal)}
              onCancel={() => setAdding(null)}
              onAdded={(kind) => {
                const { [adding.party]: _gone, ...rest } = chosen;
                const next = { ...kinds, [adding.party]: kind };
                setAdding(null);
                setChosen(rest);
                setKinds(next);
                void ask(false, takenOf(seen), true, rest, next);
              }} />
          )}
          {seen.rows.length > 0 && (
            <Rows rows={seen.rows} labels={labels} company={company} disabled={Boolean(busy)}
              onTick={(reference, on) => tick(on, reference)} onTickAll={(on) => tick(on)}
              accounts={{
                load: (q, signal) => lineAccounts(company, account.key, q, signal),
                onPick: (party, picked) => {
                  const next = { ...chosen, [party]: picked };
                  setChosen(next);
                  void ask(false, takenOf(seen), true, next);
                },
                onKind: (party, kind) => {  // the account follows the kind: the one chosen goes
                  if (kind === NEW_KIND) {
                    const row = seen.rows.find((r) => r.party === party);
                    const nature = row?.kinds?.find((k) => k.kind === row.nature);
                    if (nature) setAdding({ party, nature });
                    return;
                  }
                  const { [party]: _gone, ...rest } = chosen;
                  const next = { ...kinds, [party]: kind };
                  setChosen(rest);
                  setKinds(next);
                  void ask(false, takenOf(seen), true, rest, next);
                },
              }} />
          )}
          <p className={seen.differs ? "note tone amber" : "note"}>{seen.balances}</p>
          {seen.reconciliation && (
            <Reconciled company={company} accountKey={account.key} labels={labels} found={seen.reconciliation} period={period} />
          )}
        </>
      )}
    </>
  );
}

/** Nothing is left to load: how the period agrees with the portal (D118) — the words, the
 * rows that differ, and «Отметить сверенным» when it agrees: a change seen later, on the
 * portal or in the books, is warned about. */
function Reconciled({ company, accountKey, labels, found, period }: {
  company: string; accountKey: string; labels: Answer["labels"]; found: Reconciliation; period: { from: string; to: string };
}) {
  const [said, setSaid] = useState<{ text: string; bad?: boolean } | null>(null);
  const [busy, setBusy] = useState(false);
  const mark = () => {
    setBusy(true);
    markReconciled(company, accountKey, period).then(
      (answer) => setSaid({ text: answer.message }),
      (e) => { setBusy(false); setSaid({ text: e instanceof Problem ? e.message : String(e), bad: true }); },
    );
  };
  return (
    <>
      <p className="note"><strong>{labels.reconciledTitle}</strong> · <span className={`tone ${found.agreed ? "green" : "amber"}`}>{found.words}</span></p>
      {found.rows.length > 0 && (
        <div className="wrap">
          <table className="full">
            <thead>
              <tr><th>{labels.date}</th><th>{labels.counterparty}</th><th className="num">{labels.sum}</th><th>{labels.number}</th><th>{labels.whatDiffers}</th></tr>
            </thead>
            <tbody>
              {found.rows.map((r, i) => (
                <tr key={i}>
                  <td className="day">{r.day}</td><td>{r.who}</td><td className="num">{amount(r.amount)}</td>
                  <td>{r.number !== null && <a className="link" href={companyPath(company, `doc/${r.number}`)}>{r.number}</a>}</td>
                  <td className="tone amber">{r.state}</td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      )}
      {said ? <p className={said.bad ? "note tone red" : "note"} role={said.bad ? "alert" : "status"}>{said.text}</p>
        : found.marked ? <p className="note">{labels.reconciledAlready}</p>
        : found.agreed && <p className="note"><button type="button" className="add" disabled={busy} onClick={mark}>{labels.markReconciled}</button></p>}
    </>
  );
}
