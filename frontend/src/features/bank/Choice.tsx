/** What a person says of money from outside, the same wherever it is asked (D290, D293) — a
 * counterparty's row before a load, a draft's own line in a statement: the kind, by the way
 * the money goes, with the company's own kinds and «+ new kind»; and the account — its name
 * to press, a list to choose from. */
import { useState } from "react";
import type { Answer } from "../../shared/api/answer.ts";
import { Picker } from "../../shared/ui/Picker.tsx";
import type { LineAccount } from "./api.ts";

export type KindChoice = { kind: string; label: string };

/** The value of «+ new kind» in the list of kinds. */
const NEW_KIND = "new";

type KindProps = {
  labels: Answer["labels"];
  value: string; // a nature, «#12» — the company's own; "" — not chosen
  shown?: string; // the words of a kind the list has not (a fee that came in)
  kinds: KindChoice[];
  disabled?: boolean;
  onPick: (kind: string) => void;
  onNew?: () => void; // none — a new kind is not offered here
};

export function KindSelect({ labels, value, shown, kinds, disabled, onPick, onNew }: KindProps) {
  const known = !value || kinds.some((k) => k.kind === value);
  return (
    <select className="kind" aria-label={labels.kind} value={value} disabled={disabled}
      onChange={(e) => (e.target.value === NEW_KIND ? onNew?.() : onPick(e.target.value))}>
      {value ? null : <option value="">{labels.chooseKind}</option>}
      {!known && <option value={value}>{shown || value}</option>}
      {kinds.map((k) => <option key={k.kind} value={k.kind}>{k.label}</option>)}
      {onNew && <option value={NEW_KIND}>{labels.newKind}</option>}
    </select>
  );
}

type AccountProps = {
  labels: Answer["labels"];
  account: string; // by name; "" — not chosen
  disabled?: boolean;
  load: (q: string, signal: AbortSignal) => Promise<LineAccount[]>;
  onPick: (account: number) => void;
};

export function AccountChoice({ labels, account, disabled, load, onPick }: AccountProps) {
  const [choosing, setChoosing] = useState(false);
  if (!choosing) {
    return (
      <button type="button" className={account ? "choice" : "add"} disabled={disabled}
        onClick={() => setChoosing(true)}>{account || labels.chooseLineAccount}</button>
    );
  }
  return (
    <Picker<LineAccount> start value={null} shown={(a) => a.label} detail={(a) => a.group} label={labels.account}
      placeholder={labels.lineAccount} nothing={labels.noMatches}
      load={async (q, signal) => (await load(q, signal)).filter((a) => a.bank === null)}
      onPick={(a) => {
        setChoosing(false);
        if (a) onPick(a.account);
      }}
      onDone={() => setChoosing(false)} />
  );
}
