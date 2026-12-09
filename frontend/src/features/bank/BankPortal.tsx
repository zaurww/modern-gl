/** «ƏDV depozit с портала» (D112, D115, D272): the period to load (from the day after the
 * last loaded); «Загрузить с портала» asks the E-Taxes Reporter extension for the portal's
 * sign-in, then the server reads the portal and says what each operation becomes — nothing
 * written; a tick leaves one out; «Провести» (or «Создать черновики») writes the ticked.
 * The server decides everything; the token is asked afresh for each request. */
import { useState } from "react";
import { Problem } from "../../shared/api/http.ts";
import { companyPath } from "../../shared/lib/address.ts";
import { checkPortal, loadPortal, type PortalAnswer, type PortalPage } from "./api.ts";
import { Rows } from "./ImportRows.tsx";
import { portalToken } from "./portalToken.ts";

const takenOf = (seen: PortalAnswer) => seen.rows.filter((r) => r.ticked).map((r) => r.reference);

/** The words of the page with `{name}` filled (the words come from the server). */
const say = (text: string, values: Record<string, string>) =>
  text.replace(/\{(\w+)\}/g, (all, name: string) => values[name] ?? all);

export function BankPortal({ data }: { data: PortalPage }) {
  const { labels, company, account } = data;
  const [period, setPeriod] = useState(data.period);
  const [seen, setSeen] = useState<PortalAnswer | null>(null);
  const [busy, setBusy] = useState("");
  const [problem, setProblem] = useState("");

  /** The token, or why there is none (said on the page). */
  const signIn = async () => {
    setBusy(labels.portalWaits);
    const got = await portalToken(data.tin);
    if ("token" in got) return got.token;
    if ("noExtension" in got) setProblem(labels.noExtension);
    else if ("other" in got) setProblem(say(labels.otherFirm, { firm: `${got.other.name} · ${got.other.tin}`, own: data.tin }));
    else setProblem(labels.notSignedIn);
    setBusy("");
    return null;
  };
  const ask = async (write: boolean, take: string[] | null, post = true) => {
    const token = await signIn();
    if (!token) return;
    setBusy(labels.portalReading);
    try {
      const body = { ...period, token, take };
      setSeen(write ? await loadPortal(company, account.key, { ...body, post })
        : await checkPortal(company, account.key, body, new AbortController().signal));
      setProblem("");
    } catch (e) {
      setProblem(e instanceof Problem ? e.message : String(e));
    }
    setBusy("");
  };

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
