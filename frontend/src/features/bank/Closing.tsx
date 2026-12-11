/** Under a bank's statement (D78): the bank's balance at its end, typed from the bank's own
 * statement — Enter (or leaving the field) saves, Esc takes the typing back, an empty field
 * takes the balance back; it stands under the program's balance, to compare — and beside it what the check says: «сверена», or how far the
 * program is from the bank. A page that only reads shows the balance. Only a statement of
 * the account's list has one (`status`), not any period. */
import { useEffect, useState } from "react";
import { Problem } from "../../shared/api/http.ts";
import { amount } from "../../shared/lib/amount.ts";
import { setClosing, type OneStatement } from "./api.ts";

export function BankClosing({ data, reload }: { data: OneStatement; reload: () => void }) {
  const { labels, company, statement: s } = data;
  const saved = s.bank_closing ?? "";
  const shown = amount(saved) && !saved.startsWith("-") ? amount(saved) : saved; // zero and an overdraft — as typed
  const [typed, setTyped] = useState<string | null>(null); // null — the saved one is shown
  const [problem, setProblem] = useState("");
  useEffect(() => setTyped(null), [s.from, s.to]);
  if (data.account.cash) return null;
  const words = s.words && <span className={`tone ${s.tone ?? ""}`}>{s.words}</span>;
  if (s.status === undefined || !data.writable) return s.words ? <p className="note">{words}</p> : null;
  const save = async () => {
    if (typed === null || typed.trim() === saved) return setTyped(null);
    try {
      await setClosing(company, data.account.key, { from: s.from, to: s.to, amount: typed });
      setProblem("");
      setTyped(null);
      reload();
    } catch (e) {
      setProblem(e instanceof Problem ? e.message : String(e));
    }
  };
  return (
    <div className="bar closing">
      <span className="grow">{problem ? <span className="tone red" role="alert">{problem}</span> : words}</span>
      <label htmlFor="bank-closing">{data.account.deposit ? labels.portalClosing : labels.bankClosing}</label>
      <input id="bank-closing" className="num" value={typed ?? shown}
        placeholder={data.account.deposit ? labels.portalClosingHint : labels.bankClosingHint} onChange={(e) => setTyped(e.target.value)} onBlur={() => void save()}
        onFocus={(e) => e.target.select()}
        onKeyDown={(e) => {
          if (e.key === "Enter") void save();
          if (e.key === "Escape") (setTyped(null), setProblem(""));
        }} />
    </div>
  );
}
