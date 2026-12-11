/** What came of a load from the portal (D290): how many, how the balance agrees, the opening
 * balance to take (and to take back) — and only the lines that need a person; all of them
 * on request. */
import { useState } from "react";
import type { Answer } from "../../shared/api/answer.ts";
import { Problem } from "../../shared/api/http.ts";
import { removeOpening, takeOpening } from "./api.ts";
import { Rows } from "./ImportRows.tsx";
import type { PortalAnswer } from "./portalApi.ts";

type Props = { company: string; account: string; seen: PortalAnswer; labels: Answer["labels"] };

export function PortalLoaded({ company, account, seen, labels }: Props) {
  const [taken, setTaken] = useState(false);
  const [busy, setBusy] = useState(false);
  const [problem, setProblem] = useState("");
  const [all, setAll] = useState(false);
  const { opening } = seen;
  const now = opening && taken ? opening : seen; // whose words of the balance hold
  const waiting = seen.rows.filter((r) => r.tone === "amber" || r.tone === "red");
  const shown = all ? seen.rows : waiting;
  const act = async () => {
    setBusy(true);
    try {
      await (taken ? removeOpening(company, account) : takeOpening(company, account));
      setTaken(!taken);
      setProblem("");
    } catch (e) {
      setProblem(e instanceof Problem ? e.message : String(e));
    }
    setBusy(false);
  };
  return (
    <>
      <p className="note"><strong>{seen.summary}</strong></p>
      {opening && (
        <div className="bar">
          <span className={taken ? "note" : "note tone amber"}>{taken ? labels.openingTaken : opening.text}</span>
          <button type="button" className="plain" disabled={busy} onClick={() => void act()}>
            {taken ? labels.openingBack : opening.button}
          </button>
        </div>
      )}
      {problem && <p className="note tone red" role="alert">{problem}</p>}
      {(!opening || taken) && <p className={`note tone ${now.differs ? "amber" : "green"}`}>{now.balances}</p>}
      {shown.length > 0 && <Rows rows={shown} labels={labels} company={company} disabled />}
      {seen.rows.length > waiting.length && (
        <p className="note">
          <button type="button" className="add" onClick={() => setAll(!all)}>
            {all ? labels.hideAll : labels.showAll.replace("{n}", String(seen.rows.length))}
          </button>
        </p>
      )}
    </>
  );
}
