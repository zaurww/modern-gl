/** The opening balance the account's first statement says (2026-12-10): no balance entered,
 * every statement says «fərq» — the page says why in words and takes the bank's balance
 * with one button. */
import { useState } from "react";
import { Problem } from "../../shared/api/http.ts";
import { takeOpening, type Opening } from "./api.ts";

type Props = { company: string; account: string; offer: Opening; reload: () => void };

export function OpeningOffer({ company, account, offer, reload }: Props) {
  const [busy, setBusy] = useState(false);
  const [problem, setProblem] = useState("");
  const take = async () => {
    setBusy(true);
    try {
      await takeOpening(company, account);
      reload();
    } catch (e) {
      setProblem(e instanceof Problem ? e.message : String(e));
      setBusy(false);
    }
  };
  return (
    <>
      <div className="bar">
        <span className="grow note tone amber">{offer.text}</span>
        <button type="button" className="plain" disabled={busy} onClick={() => void take()}>{offer.button}</button>
      </div>
      {problem && <p className="note tone red" role="alert">{problem}</p>}
    </>
  );
}
