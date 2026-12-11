/** The company's card: its name and VÖEN — the tax portal's pages need the VÖEN (D113). Read
 * only without `--write`. A new name is a new address: the page goes there. */
import { useState } from "react";
import { Problem } from "../../shared/api/http.ts";
import { companyPath } from "../../shared/lib/address.ts";
import { saveCompany, type CompanyCard } from "./api.ts";

export function CardForm({ data }: { data: CompanyCard }) {
  const { labels, card, writable } = data;
  const [name, setName] = useState(card.name);
  const [tin, setTin] = useState(card.tin);
  const [said, setSaid] = useState<{ text: string; bad: boolean } | null>(null);
  const [busy, setBusy] = useState(false);
  const save = async () => {
    setBusy(true);
    try {
      const done = await saveCompany(data.company, name, tin);
      if (done.name !== data.company) {
        location.href = companyPath(done.name, "company");
        return;
      }
      setSaid({ text: labels.saved, bad: false });
    } catch (e) {
      setSaid({ text: e instanceof Problem ? e.message : String(e), bad: true });
    }
    setBusy(false);
  };
  const changed = name !== card.name || tin !== card.tin;
  return (
    <form className="card" onSubmit={(e) => { e.preventDefault(); void save(); }}>
      <label htmlFor="name">{labels.companyName}</label>
      <input id="name" value={name} readOnly={!writable}
        onChange={(e) => { setName(e.target.value); setSaid(null); }} />
      <label htmlFor="tin">{labels.companyTin}</label>
      <input id="tin" inputMode="numeric" maxLength={10} value={tin} readOnly={!writable}
        onChange={(e) => { setTin(e.target.value); setSaid(null); }} />
      <p className="hint">{labels.tinHint}</p>
      {said && <p className={said.bad ? "note tone red" : "note tone green"} role="status">{said.text}</p>}
      {writable && (
        <div className="buttons">
          <button type="submit" className="primary" disabled={busy || !changed}>{labels.save}</button>
        </div>
      )}
      <p className="hint"><a href={companyPath(data.company, "bindings")}>{labels.accountBindings}</a></p>
    </form>
  );
}
