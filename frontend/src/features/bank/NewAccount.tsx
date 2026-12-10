/** «Новый счёт» (D78): the kind (manat, currency, ƏDV deposit, card), the IBAN — it names the
 * bank and the name (the ƏDV deposit is named by itself, no field); the GL account is never
 * asked: it follows the kind on the server. Made, the account's statements open — or, from a
 * statement's line that lacks it (`start`, `onMade`), the line is checked again. */
import { useState } from "react";
import { Problem } from "../../shared/api/http.ts";
import { companyPath } from "../../shared/lib/address.ts";
import type { Answer } from "../../shared/api/answer.ts";
import { addAccount, type NewAccount, type NewAccountForm } from "./api.ts";

const DEPOSIT = "vat_deposit";
const FOREIGN = ["currency", "card"];

type Props = {
  data: Pick<Answer, "labels" | "company">;
  form: NewAccountForm;
  start?: Partial<NewAccount>;
  onMade?: (key: string) => void;
  onCancel?: () => void;
};

export function NewAccountCard({ data, form, start, onMade, onCancel }: Props) {
  const { labels, company } = data;
  const [value, setValue] = useState<NewAccount>({ kind: form.kinds[0].kind, iban: "", currency: "", name: "", digits: "", ...start });
  const [busy, setBusy] = useState(false);
  const [problem, setProblem] = useState("");
  const set = (part: Partial<NewAccount>) => { setValue({ ...value, ...part }); setProblem(""); };
  const kind = form.kinds.find((k) => k.kind === value.kind) ?? form.kinds[0];
  const foreign = FOREIGN.includes(value.kind);
  const save = async () => {
    setBusy(true);
    try {
      const made = await addAccount(company, value);
      if (onMade) onMade(made.key);
      else location.href = companyPath(company, `bank/${made.key}`);
    } catch (e) {
      setProblem(e instanceof Problem ? e.message : String(e));
      setBusy(false);
    }
  };
  return (
    <form className="card" onSubmit={(e) => { e.preventDefault(); void save(); }}>
      <label htmlFor="kind">{labels.accountKind}</label>
      <select id="kind" autoFocus value={value.kind} onChange={(e) => set({ kind: e.target.value })}>
        {form.kinds.map((k) => <option key={k.kind} value={k.kind}>{k.title}</option>)}
      </select>
      <p className="hint">{kind.hint}</p>
      {value.kind !== DEPOSIT && (
        <>
          <label htmlFor="iban">{labels.iban}</label>
          <input id="iban" value={value.iban} placeholder="AZ00 XXXX 0000 0000 0000 0000 0000"
            onChange={(e) => set({ iban: e.target.value })} />
        </>
      )}
      {foreign && (
        <>
          <label htmlFor="currency">{labels.accountCurrency}</label>
          <select id="currency" value={value.currency} onChange={(e) => set({ currency: e.target.value })}>
            <option value="">AZN</option>
            {form.currencies.map((c) => <option key={c.id} value={String(c.id)}>{c.code}</option>)}
          </select>
        </>
      )}
      {value.kind === "card" && (
        <>
          <label htmlFor="digits">{labels.cardDigits}</label>
          <input id="digits" inputMode="numeric" maxLength={4} value={value.digits}
            onChange={(e) => set({ digits: e.target.value })} />
        </>
      )}
      {value.kind !== DEPOSIT && (
        <>
          <label htmlFor="name">{labels.accountName}</label>
          <input id="name" value={value.name} onChange={(e) => set({ name: e.target.value })} />
          <p className="hint">{labels.nameHint}</p>
        </>
      )}
      {problem && <p className="note tone red" role="alert">{problem}</p>}
      <div className="buttons">
        <button type="submit" className="primary" disabled={busy}>{labels.add}</button>
        {onCancel && <button type="button" className="plain" disabled={busy} onClick={onCancel}>{labels.cancel}</button>}
      </div>
    </form>
  );
}
