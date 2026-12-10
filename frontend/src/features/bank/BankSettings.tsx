/** «Настройки банка» (D62, D78, D184, D282): the accounts the bank's lines go to by
 * themselves — the fee, the advances, what nobody knows yet — and the account of each kind
 * of the company's own; accounts by name (D276). «Сохранить» saves all; fees loaded before
 * the fee account was named are offered to move there, in the open period only. */
import { useState } from "react";
import { Problem } from "../../shared/api/http.ts";
import { Picker } from "../../shared/ui/Picker.tsx";
import { type LineValue } from "./api.ts";
import { lineAccountsAny, saveSettings, type BankSettingsPage } from "./settingsApi.ts";

const label = (item: { label: string }) => item.label;

export function BankSettings({ data }: { data: BankSettingsPage }) {
  const { labels, company } = data;
  const [roles, setRoles] = useState(data.roles);
  const [kinds, setKinds] = useState(data.kinds);
  const [fees, setFees] = useState(data.feesElsewhere);
  const [said, setSaid] = useState<{ text: string; bad?: boolean } | null>(null);
  const [busy, setBusy] = useState(false);
  const save = async (moveFees = false) => {
    setBusy(true);
    try {
      const answer = await saveSettings(company, {
        roles: Object.fromEntries(roles.map((r) => [r.role, r.account?.id ?? null])),
        kinds: Object.fromEntries(kinds.map((k) => [String(k.id), k.account?.id ?? null])),
        moveFees,
      });
      setSaid({ text: answer.message });
      setFees(answer.feesElsewhere);
    } catch (e) {
      setSaid({ text: e instanceof Problem ? e.message : String(e), bad: true });
    }
    setBusy(false);
  };
  const cell = (value: LineValue | null, nothing: string, name: string, pick: (a: LineValue | null) => void) => (
    <Picker<LineValue> value={value} shown={label} label={name} placeholder={nothing} nothing={labels.noMatches}
      load={(q, signal) => lineAccountsAny(company, q, signal)}
      onPick={(a) => { pick(a); setSaid(null); }} onDone={() => undefined} />
  );
  return (
    <form className="card wide" onSubmit={(e) => { e.preventDefault(); void save(); }}>
      {roles.map((r, i) => (
        <div key={r.role}>
          <label>{r.label}</label>
          {cell(r.account, r.nothing, r.label, (account) => setRoles(roles.map((x, n) => (n === i ? { ...x, account } : x))))}
          <p className="hint">{r.hint}</p>
        </div>
      ))}
      {kinds.length > 0 && <h2>{labels.ownKinds}</h2>}
      {kinds.map((k, i) => (
        <div key={k.id}>
          <label>{k.label}</label>
          {cell(k.account, labels.kindAccount, k.label, (account) => setKinds(kinds.map((x, n) => (n === i ? { ...x, account } : x))))}
        </div>
      ))}
      {said && <p className={said.bad ? "note tone red" : "note tone green"} role={said.bad ? "alert" : "status"}>{said.text}</p>}
      {fees > 0 && said && !said.bad && (
        <p className="note">
          {labels.feesElsewhere.replace("{n}", String(fees))}{" "}
          <button type="button" className="add" disabled={busy} onClick={() => void save(true)}>{labels.moveFees}</button>
        </p>
      )}
      <div className="buttons">
        <button type="submit" className="primary" disabled={busy}>{labels.save}</button>
      </div>
    </form>
  );
}
