/** «Коды привязки счетов» (D294): where each module posts by itself — a block a module, a
 * row a rule: what it is, and the account (by name, D276). An empty cell says, in grey, what
 * the program takes meanwhile. «Сохранить» saves the blocks touched, each by its own section. */
import { useState } from "react";
import { Problem } from "../../shared/api/http.ts";
import { Picker } from "../../shared/ui/Picker.tsx";
import { accounts, saveBlock, type Account, type BindingsPage, type Offer } from "./api.ts";
import { picked, rowsOf, shown } from "./model.ts";

const label = (item: { label: string }) => item.label;

export function BindingsForm({ data }: { data: BindingsPage }) {
  const { labels, company, writable } = data;
  const [blocks, setBlocks] = useState(data.blocks);
  const [touched, setTouched] = useState<string[]>([]);
  const [said, setSaid] = useState<{ text: string; bad?: boolean } | null>(null);
  const [offers, setOffers] = useState<Record<string, Offer>>({});
  const [busy, setBusy] = useState(false);
  const pick = (section: string, key: string, account: Account | null) => {
    setBlocks(blocks.map((b) => (b.section === section ? picked(b, key, account) : b)));
    setTouched(touched.includes(section) ? touched : [...touched, section]);
    setSaid(null);
  };
  const save = async (sections: string[], action?: string) => {
    setBusy(true);
    try {
      let text = labels.saved;
      const left = { ...offers };
      for (const block of blocks.filter((b) => sections.includes(b.section))) {
        const answer = await saveBlock(company, block.section, rowsOf(block), action);
        text = answer.message;
        if (answer.offer) left[block.section] = answer.offer;
        else delete left[block.section];
      }
      setOffers(left);
      setTouched(touched.filter((s) => !sections.includes(s)));
      setSaid({ text });
    } catch (e) {
      setSaid({ text: e instanceof Problem ? e.message : String(e), bad: true });
    }
    setBusy(false);
  };
  const visible = blocks.filter(shown);
  if (visible.length === 0) return <p className="hint">{labels.bindingsEmpty}</p>;
  return (
    <form className="card wide pairs" onSubmit={(e) => { e.preventDefault(); void save(touched); }}>
      <p className="hint">{labels.bindingsHint}</p>
      {visible.map((block) => (
        <section key={block.section}>
          <h2>{block.title}</h2>
          {block.groups.filter((g) => g.rows.length > 0).map((group) => (
            <div key={group.title}>
              <h3>{group.title}</h3>
              {group.hint && <p className="hint">{group.hint}</p>}
              {group.rows.map((r) => (
                <div className="pair" key={r.key}>
                  <label>{r.label}{r.hint && <span className="hint">{r.hint}</span>}</label>
                  {writable ? (
                    <Picker<Account> value={r.account} shown={label} detail={(a) => a.group ?? ""} label={r.label} placeholder={r.nothing}
                      nothing={labels.noMatches} load={(q, signal) => accounts(company, q, signal)}
                      onPick={(a) => pick(block.section, r.key, a)} onDone={() => undefined} />
                  ) : (
                    <span className={r.account ? undefined : "hint"}>{r.account?.label ?? r.nothing}</span>
                  )}
                </div>
              ))}
            </div>
          ))}
          {offers[block.section] && said && !said.bad && (
            <p className="note">
              {offers[block.section].text}{" "}
              <button type="button" className="add" disabled={busy}
                onClick={() => void save([block.section], offers[block.section].action)}>
                {offers[block.section].button}
              </button>
            </p>
          )}
        </section>
      ))}
      {said && <p className={said.bad ? "note tone red" : "note tone green"} role={said.bad ? "alert" : "status"}>{said.text}</p>}
      {writable && (
        <div className="buttons">
          <button type="submit" className="primary" disabled={busy || touched.length === 0}>{labels.save}</button>
        </div>
      )}
    </form>
  );
}
