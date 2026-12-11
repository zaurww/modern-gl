/** «ƏDV depozit с портала» (D112, D115, D272): the period to load (from the day after the
 * last loaded); «Загрузить с портала» — the server reads the portal (signing in by the
 * program's own window when needed, D273) and says what each operation becomes — nothing
 * written; the user looks through them by counterparty (`Review`, D290); «Провести» — the
 * one button, drafts only — in «⋯»; then what came of it (`PortalLoaded`).
 * The server decides everything; the browser never sees the portal's sign-in. While the
 * server reads the portal or writes, the page asks every second how far it got and counts
 * the seconds: a load that goes on is seen to go on. */
import { useEffect, useRef, useState } from "react";
import { Problem } from "../../shared/api/http.ts";
import { companyPath } from "../../shared/lib/address.ts";
import { More } from "../../shared/ui/More.tsx";
import { PeriodPicker } from "../../shared/ui/PeriodPicker.tsx";
import { HeaderAction } from "../../shared/ui/Shell.tsx";
import { lineAccounts } from "./api.ts";
import { Rows } from "./ImportRows.tsx";
import { NewKind } from "./NewKind.tsx";
import { bindPortal, checkPortal, loadPortal, portalProgress, signInPortal, type PortalAnswer, type PortalPage } from "./portalApi.ts";
import { PortalLoaded } from "./PortalLoaded.tsx";
import { Reconciled } from "./Reconciled.tsx";
import { Review } from "./Review.tsx";
import { setFolder } from "./reviewApi.ts";
import { read, undecided, withKind, written, type Decisions } from "./reviewModel.ts";

/** The operations to load: every one that can be, but those left out. */
const takenOf = (d: Decisions, seen: PortalAnswer) =>
  seen.rows.filter((r) => r.ticked !== null && !d.left.has(r.reference)).map((r) => r.reference);

/** What a request says of the decisions; nothing seen yet — the portal is read anew. */
/** Where the decisions wait while the page is away: this browser tab, by the period read. */
const keptAt = (company: string, key: string, p: { from: string; to: string }) => `portal:${company}:${key}:${p.from}:${p.to}`;
const keep = (at: string, d: Decisions | null) => {
  try {
    if (d) sessionStorage.setItem(at, written(d));
    else sessionStorage.removeItem(at);
  } catch { /* no storage: the decisions live as long as the page */ }
};
const keptDecisions = (at: string): Decisions => {
  try {
    return read(sessionStorage.getItem(at));
  } catch {
    return undecided;
  }
};

const bodyOf = (d: Decisions, seen: PortalAnswer | null) => ({
  take: seen ? takenOf(d, seen) : null, accounts: d.accounts, kinds: d.kinds, confirmed: [...d.confirmed],
});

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
  const at = keptAt(company, account.key, period);
  // back on the page: what was read is kept by the server, what was answered — here
  const [decisions, setDecisions] = useState<Decisions>(() => (data.kept ? keptDecisions(at) : undecided));
  const [adding, setAdding] = useState<{ key: string; nature: { kind: string; label: string } } | null>(null);
  const reading = busy === labels.portalReads;
  const progress = useProgress(reading, company, account.key, labels.seconds);
  const accounts = (q: string, signal: AbortSignal) => lineAccounts(company, account.key, q, signal);

  const asked = useRef(0); // the last request: an answer to an earlier one is late
  /** Signed in first (the program's window, when no sign-in lives), then the server reads
   * the portal; `write` — the operations into the books, posted or (`post`) drafts; `kept` —
   * the page came back: what the server read a moment ago is shown, the portal not read. */
  const ask = async (write: boolean, post = true, kept = false): Promise<void> => {
    ++asked.current;
    const body = { ...period, ...bodyOf(decisions, seen), kept };
    if (!kept && !seen) keep(at, null); // read anew: the answers to the old reading go
    setBusy(labels.portalWaits);
    try {
      // what was read a moment ago needs no portal: no sign-in, no window
      const signed = kept ? {} : await signInPortal(company, account.key);
      if (signed.ask) {
        setQuestion({ ask: signed.ask, tin: signed.askTin ?? "" });
        setBusy("");
        return;
      }
      setBusy(labels.portalReads);
      const answer = write ? await loadPortal(company, account.key, { ...body, post })
        : await checkPortal(company, account.key, body, new AbortController().signal);
      setSeen(answer);
      setProblem("");
      if (write) keep(at, null);
      // the operations left out before the page went away: the balances said without them
      else if (kept && decisions.left.size) recheck(decisions, answer);
    } catch (e) {
      setProblem(e instanceof Problem ? e.message : String(e));
    }
    setBusy("");
  };
  /** A decision is shown at once; what it changes — the account, the balance — the server
   * says a moment later, the page goes on meanwhile. */
  const decide = (next: Decisions) => {
    setDecisions(next);
    keep(at, next);
    recheck(next, seen);
  };
  const recheck = (next: Decisions, shown: PortalAnswer | null) => {
    const mine = ++asked.current;
    const body = { ...period, ...bodyOf(next, shown) };
    checkPortal(company, account.key, body, new AbortController().signal).then(
      (answer) => {
        if (mine !== asked.current) return;
        setSeen(answer);
        setProblem("");
      },
      (e) => {
        if (mine === asked.current) setProblem(e instanceof Problem ? e.message : String(e));
      },
    );
  };

  /** «Загрузить с портала» was pressed on the account's page, for this period: the portal
   * is read at once — the same button is not pressed twice (once: `started`). */
  const started = useRef(false);
  useEffect(() => {
    if (!(data.start || data.kept) || started.current) return;
    started.current = true;
    void ask(false, true, data.kept);
  }, []);

  /** «Да» — the portal's firm is this company: remember its VÖEN, then read the portal. */
  const bind = async (tin: string) => {
    setBusy(labels.portalWaits);
    try {
      await bindPortal(company, account.key, tin);
      setQuestion(null);
      await ask(false);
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
  const taken = seen ? takenOf(decisions, seen) : [];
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
              <More label={labels.more} items={[{ label: labels.draftsOnly, run: () => void ask(true, false) }]} />
            )}
            <button type="button" className="primary" disabled={Boolean(busy) || !taken.length}
              onClick={() => void ask(true)}>{labels.postCount.replace("{n}", String(taken.length))}</button>
          </>
        ) : (
          <button type="button" className="primary" disabled={Boolean(busy)} onClick={() => void ask(false)}>
            {labels.loadPortal}
          </button>
        )}
      </HeaderAction>
      {problem && <p className="note tone red" role="alert">{problem}</p>}
      {(!seen || written) && <p className={!seen && data.again ? "note tone amber" : "note"}>{seen ? seen.loaded : data.loaded}</p>}
      {!seen && data.again && <p className="note tone amber">{labels.loadAgain}</p>}
      {(seen ? seen.changes : data.changes).map((text) => <p key={text} className="note tone amber">{text}</p>)}
      {seen && written && <PortalLoaded company={company} account={account.key} seen={seen} labels={labels} />}
      {seen && !written && (
        <>
          <p className="note"><strong>{seen.summary}</strong></p>
          <p className={seen.differs ? "note tone amber" : "note"}>{seen.balances}</p>
          {adding && (
            <NewKind company={company} nature={adding.nature} labels={labels} load={accounts} onCancel={() => setAdding(null)}
              onAdded={(kind) => {
                setAdding(null);
                decide(withKind(decisions, seen.groups ?? [], [adding.key], kind));
              }} />
          )}
          {seen.canWrite ? (
            <Review seen={seen} labels={labels} decisions={decisions} decide={decide} loadAccounts={accounts}
              onFolder={(parties, group) => void setFolder(company, parties, group).then(
                () => decide(decisions), // the accounts are the folder's now: asked again
                (e) => setProblem(e instanceof Problem ? e.message : String(e)),
              )}
              disabled={Boolean(busy)}
              onNewKind={(key, kind) => {
                const way = seen.groups?.find((g) => g.key === key)?.direction ?? "out";
                const nature = seen.kinds?.[way].find((k) => k.kind === kind);
                if (nature) setAdding({ key, nature });
              }} />
          ) : seen.rows.length > 0 && <Rows rows={seen.rows} labels={labels} company={company} disabled />}
        </>
      )}
      {seen?.reconciliation && !seen.opening && (
        <Reconciled company={company} accountKey={account.key} labels={labels} found={seen.reconciliation} period={period} />
      )}
    </>
  );
}
