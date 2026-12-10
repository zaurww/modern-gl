/** A kind of the company's own (D282), added from the portal's list: under the nature the
 * line has, its name and — if the kind posts elsewhere than the nature's account — the
 * account. The book's account is set once here: every operation of the kind goes there. */
import { useState } from "react";
import type { Answer } from "../../shared/api/answer.ts";
import { Problem } from "../../shared/api/http.ts";
import { Picker } from "../../shared/ui/Picker.tsx";
import { type LineAccount } from "./api.ts";
import { addKind } from "./portalApi.ts";

type Props = {
  company: string;
  nature: { kind: string; label: string };
  labels: Answer["labels"];
  load: (q: string, signal: AbortSignal) => Promise<LineAccount[]>;
  onAdded: (kind: string) => void;
  onCancel: () => void;
};

export function NewKind({ company, nature, labels, load, onAdded, onCancel }: Props) {
  const [name, setName] = useState("");
  const [account, setAccount] = useState<LineAccount | null>(null);
  const [problem, setProblem] = useState("");
  const add = async () => {
    try {
      const made = await addKind(company, { nature: nature.kind, name, account: account?.account ?? null });
      onAdded(made.kind);
    } catch (e) {
      setProblem(e instanceof Problem ? e.message : String(e));
    }
  };
  return (
    <>
      <div className="bar">
        <span className="where">{nature.label} ·</span>
        <input aria-label={labels.kindName} placeholder={labels.kindName} autoFocus value={name}
          onChange={(e) => setName(e.target.value)}
          onKeyDown={(e) => { if (e.key === "Enter") void add(); if (e.key === "Escape") onCancel(); }} />
        <span className="grow">
          <Picker<LineAccount> value={account} shown={(a) => a.label} detail={(a) => a.group} label={labels.account}
            placeholder={labels.kindAccount} nothing={labels.noMatches}
            load={async (q, signal) => (await load(q, signal)).filter((a) => a.bank === null)}
            onPick={setAccount} onDone={() => undefined} />
        </span>
        <button type="button" className="plain" onClick={onCancel}>{labels.no}</button>
        <button type="button" className="plain" disabled={!name.trim()} onClick={() => void add()}>{labels.add}</button>
      </div>
      {problem && <p className="note tone red" role="alert">{problem}</p>}
    </>
  );
}
