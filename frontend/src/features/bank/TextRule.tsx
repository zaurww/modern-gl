/** «The purpose has these words — the account is that» (D305), answered over the lines that
 * wait: the words, the account, and — when the account keeps a directory (an expense's
 * item) — its element, which the rule names from then on (D306). An account that asks for
 * nothing answers at once; one that asks waits for «Применить». */
import { useState } from "react";
import { Picker } from "../../shared/ui/Picker.tsx";
import { answerText, lineAccounts, lineValues, newCounterparty, type LineAccount, type LineValue, type OneStatement } from "./api.ts";
import type { Marked } from "./useMarked.ts";

const label = (item: { label: string }) => item.label;

export function TextRuleForm({ data, marked }: { data: OneStatement; marked: Marked }) {
  const { labels, company, account } = data;
  const [words, setWords] = useState("");
  const [chosen, setChosen] = useState<LineAccount | null>(null);
  const [value, setValue] = useState<LineValue | null>(null);
  const [choosing, setChoosing] = useState(false);
  const short = words.trim().length < 3;
  const asked = chosen?.analytics ?? null;
  const send = (to: LineAccount, item: LineValue | null) =>
    void answerText(company, account.key, words, to.account, item?.id ?? null).then((done) => {
      setWords("");
      setChosen(null);
      setValue(null);
      marked.done(done);
    }, marked.failed);
  return (
    <p className="bar">
      <input className="search" value={words} placeholder={labels.textWords} aria-label={labels.textWords}
        onChange={(e) => setWords(e.target.value)} />
      {choosing ? (
        <Picker<LineAccount> start value={null} shown={label} detail={(a) => a.group} label={labels.account}
          placeholder={labels.lineAccount} nothing={labels.noMatches}
          load={async (q, signal) => (await lineAccounts(company, account.key, q, signal)).filter((a) => a.bank === null)}
          onPick={(a) => {
            setChoosing(false);
            if (!a) return;
            setValue(null);
            if (a.analytics) setChosen(a);
            else send(a, null);
          }}
          onDone={() => setChoosing(false)} />
      ) : (
        <button type="button" className={chosen ? "choice" : "add"} disabled={short} onClick={() => setChoosing(true)}>
          {chosen?.label ?? labels.textWhat}
        </button>
      )}
      {chosen && asked && (
        <>
          <Picker<LineValue> key={chosen.id} value={value} shown={label} label={asked.name} placeholder={asked.name}
            nothing={labels.noMatches} load={(q, signal) => lineValues(company, asked.kind, q, signal)}
            create={{
              offer: (name) => labels.addValue.replace("{name}", name).replace("{kind}", asked.name),
              make: (name) => newCounterparty(company, asked.kind, name),
            }}
            onPick={setValue} onDone={() => undefined} />
          <button type="button" className="add" disabled={short} onClick={() => send(chosen, value)}>{labels.apply}</button>
        </>
      )}
    </p>
  );
}
