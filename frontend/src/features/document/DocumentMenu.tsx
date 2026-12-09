/** «⋯» of a document: copy it, unpost it, delete it — as the server allows (`actions`).
 * Unposting and deleting ask first, with the reason the journal of actions keeps (D96). */
import { useState } from "react";
import { Problem } from "../../shared/api/http.ts";
import { companyPath } from "../../shared/lib/address.ts";
import { More, type MoreItem } from "../../shared/ui/More.tsx";
import { changeDocument, type Document } from "./api.ts";

type Change = "unpost" | "delete";

function Ask({ data, what, close }: { data: Document; what: Change; close: () => void }) {
  const { labels, company, document } = data;
  const [reason, setReason] = useState("");
  const [busy, setBusy] = useState(false);
  const [problem, setProblem] = useState("");
  const posted = document.status === "posted";
  const n = String(document.number);
  const question = what === "unpost" ? labels.unpostAsk : posted ? labels.deletePostedAsk : labels.deleteDraftAsk;
  const go = () => {
    setBusy(true);
    changeDocument(company, what, document.number, reason).then(
      () => (what === "delete" ? location.assign(companyPath(company, "journal")) : location.reload()),
      (e) => {
        setBusy(false);
        setProblem(e instanceof Problem ? e.message : String(e));
      },
    );
  };
  return (
    <form className="ask" onSubmit={(e) => (e.preventDefault(), go())}>
      <p>{question.replace("{n}", n)}</p>
      {posted && (
        <input autoFocus aria-label={labels.reason} placeholder={labels.reason} value={reason}
          onChange={(e) => setReason(e.target.value)} />
      )}
      {problem && <p className="check bad" role="alert">{problem}</p>}
      <div className="buttons">
        <button type="button" className="plain" onClick={close}>{labels.cancel}</button>
        <button type="submit" className="danger" disabled={busy} autoFocus={!posted}>
          {what === "unpost" ? labels.unpost : labels.delete}
        </button>
      </div>
    </form>
  );
}

export function DocumentMenu({ data }: { data: Document }) {
  const { labels, company, document, actions } = data;
  const asks = (what: Change) => (close: () => void) => <Ask data={data} what={what} close={close} />;
  const items: MoreItem[] = [];
  if (actions.copy) {
    const copy = companyPath(company, "doc/new", { copy: String(document.number) });
    items.push({ label: labels.copy, run: () => location.assign(copy) });
  }
  if (actions.unpost) items.push({ label: labels.unpost, ask: asks("unpost") });
  if (actions.delete) items.push({ label: labels.delete, ask: asks("delete") });
  return <More items={items} label={labels.more} />;
}
