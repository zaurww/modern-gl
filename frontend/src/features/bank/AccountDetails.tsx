/** «⋯ → Реквизиты счёта…» of an account's statements (D78): its name, IBAN, the card's last
 * digits, and «Счёт закрыт» — a closed account stays in the list, at the end of its group.
 * The kind and the GL account are not asked: they were chosen when the account was made. */
import { useState } from "react";
import { Problem } from "../../shared/api/http.ts";
import { setDetails, type AccountDetails, type BankStatements } from "./api.ts";

type Props = { data: BankStatements; details: AccountDetails; onCancel: () => void };

export function AccountDetailsCard({ data, details, onCancel }: Props) {
  const { labels, company } = data;
  const [value, setValue] = useState(details);
  const [busy, setBusy] = useState(false);
  const [problem, setProblem] = useState("");
  const set = (part: Partial<AccountDetails>) => { setValue({ ...value, ...part }); setProblem(""); };
  const save = async () => {
    setBusy(true);
    try {
      await setDetails(company, data.account.key, value);
      location.reload(); // the name is in the header
    } catch (e) {
      setProblem(e instanceof Problem ? e.message : String(e));
      setBusy(false);
    }
  };
  return (
    <form className="card" onSubmit={(e) => { e.preventDefault(); void save(); }}
      onKeyDown={(e) => e.key === "Escape" && onCancel()}>
      <label htmlFor="name">{labels.accountName}</label>
      <input id="name" autoFocus value={value.name} onChange={(e) => set({ name: e.target.value })} />
      {value.iban !== null && (
        <>
          <label htmlFor="iban">{labels.iban}</label>
          <input id="iban" value={value.iban} placeholder="AZ00 XXXX 0000 0000 0000 0000 0000"
            onChange={(e) => set({ iban: e.target.value })} />
        </>
      )}
      {value.card && (
        <>
          <label htmlFor="digits">{labels.cardDigits}</label>
          <input id="digits" inputMode="numeric" maxLength={4} value={value.digits}
            onChange={(e) => set({ digits: e.target.value })} />
        </>
      )}
      <label className="check">
        <input type="checkbox" checked={value.closed} onChange={(e) => set({ closed: e.target.checked })} />
        {labels.accountClosed}
      </label>
      <p className="hint">{labels.closedHint}</p>
      {problem && <p className="note tone red" role="alert">{problem}</p>}
      <div className="buttons">
        <button type="submit" className="primary" disabled={busy}>{labels.save}</button>
        <button type="button" className="plain" disabled={busy} onClick={onCancel}>{labels.cancel}</button>
      </div>
    </form>
  );
}
