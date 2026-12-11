/** «Коды привязки счетов» (D294): where each module posts by itself — a table like the
 * program's other lists: what, the account (by name, D276), and whose the choice is — the
 * company's, the program's own, or a load will ask. A block a module, its rules in groups;
 * a group where everything is the program's own choice stays folded. A click on an account
 * changes it; «Сохранить» saves what was changed, each block by its own section. What is
 * loaded already and stands elsewhere is offered to be moved (D298), never moved unasked. */
import { Fragment, useState } from "react";
import { Problem } from "../../shared/api/http.ts";
import { Picker } from "../../shared/ui/Picker.tsx";
import { Toggle } from "../../shared/ui/Toggle.tsx";
import { accounts, saveBlock, type Account, type BindingsPage, type Group, type Row } from "./api.ts";
import { counts, opens, picked, rowsOf, shown } from "./model.ts";

const label = (item: { label: string }) => item.label;
const TONES = { set: "", auto: "hint", ask: "tone amber" };

export function BindingsForm({ data }: { data: BindingsPage }) {
  const { labels, company, writable } = data;
  const [blocks, setBlocks] = useState(data.blocks);
  const [changed, setChanged] = useState<ReadonlySet<string>>(new Set()); // "section key"
  const [editing, setEditing] = useState("");
  const [folded, setFolded] = useState<Record<string, boolean>>({});
  const [said, setSaid] = useState<{ text: string; bad?: boolean } | null>(null);
  const [busy, setBusy] = useState(false);
  const words = { set: labels.stateSet, auto: labels.stateAuto, ask: labels.stateAsk };
  const pick = (section: string, row: Row, account: Account | null) => {
    const id = `${section} ${row.key}`;
    setBlocks(blocks.map((b) => (b.section === section ? picked(b, row.key, account) : b)));
    setChanged(new Set(changed).add(id));
    setEditing("");
    setSaid(null);
  };
  const save = async (sections: string[], action?: string) => {
    setBusy(true);
    try {
      let text = labels.saved;
      let next = blocks;
      for (const block of blocks.filter((b) => sections.includes(b.section))) {
        const mine = new Set([...changed].filter((id) => id.startsWith(`${block.section} `)).map((id) => id.slice(block.section.length + 1)));
        const answer = await saveBlock(company, block.section, rowsOf(block, mine), action);
        text = answer.message;
        next = next.map((b) => (b.section === block.section ? { ...b, offer: answer.offer } : b));
      }
      setBlocks(next);
      setChanged(new Set([...changed].filter((id) => !sections.some((s) => id.startsWith(`${s} `)))));
      setSaid({ text });
    } catch (e) {
      setSaid({ text: e instanceof Problem ? e.message : String(e), bad: true });
    }
    setBusy(false);
  };
  const touched = [...new Set([...changed].map((id) => id.split(" ")[0]))];
  const summary = (group: Group) => {
    const n = counts(group);
    return [
      n.set && labels.countSet.replace("{n}", String(n.set)),
      n.auto && labels.countAuto.replace("{n}", String(n.auto)),
      n.ask && labels.countAsk.replace("{n}", String(n.ask)),
    ].filter(Boolean).join(" · ");
  };
  const visible = blocks.filter(shown);
  if (visible.length === 0) return <p className="hint">{labels.bindingsEmpty}</p>;
  return (
    <form onSubmit={(e) => { e.preventDefault(); void save(touched); }}>
      <p className="hint">{labels.bindingsHint}</p>
      {visible.map((block) => block.offer && (
        <p className="note" key={block.section}>
          {block.offer.text}{" "}
          <button type="button" className="add" disabled={busy || changed.size > 0}
            onClick={() => void save([block.section], block.offer?.action)}>
            {block.offer.button}
          </button>
        </p>
      ))}
      <div className="wrap">
        <table className="full list rows bindings">
          <thead>
            <tr><th>{labels.bindingWhat}</th><th>{labels.account}</th><th>{labels.bindingState}</th></tr>
          </thead>
          <tbody>
            {visible.map((block) => block.groups.filter((g) => g.rows.length > 0).map((group, n) => {
              const id = `${block.section} ${group.title}`;
              const open = !(folded[id] ?? !opens(group, n === 0));
              return (
                <Fragment key={id}>
                  <tr className="group" style={{ cursor: "pointer" }}
                    onClick={(e) => { if (!(e.target as HTMLElement).closest("button")) setFolded({ ...folded, [id]: open }); }}>
                    <td colSpan={3}>
                      <span className="opens">
                        <Toggle open={open} labels={labels} onToggle={(on) => setFolded({ ...folded, [id]: !on })} />
                        <span>{block.title} · {group.title}<span className="hint"> · {summary(group)}</span></span>
                      </span>
                    </td>
                  </tr>
                  {open && group.rows.map((r) => {
                    const cell = `${block.section} ${r.key}`;
                    return (
                      <tr key={r.key}>
                        <td className="grow">{r.label}{r.hint && <span className="hint">{r.hint}</span>}</td>
                        <td className="account"
                          onKeyDown={(e) => { if (e.key === "Escape") setEditing(""); }}
                          onBlur={() => setTimeout(() => setEditing((now) => (now === cell ? "" : now)), 200)}>
                          {writable && editing === cell ? (
                            <Picker<Account> value={r.account} shown={label} detail={(a) => a.group ?? ""} label={r.label}
                              placeholder={r.nothing} nothing={labels.noMatches} load={(q, signal) => accounts(company, q, signal)}
                              onPick={(a) => pick(block.section, r, a)} onDone={() => setEditing("")} />
                          ) : (
                            <button type="button" className={r.account ? "pick" : "pick hint"} disabled={!writable}
                              onClick={() => {
                                setEditing(cell);
                                requestAnimationFrame(() => document.querySelector<HTMLElement>("table.bindings td.account input")?.focus());
                              }}>
                              {r.account?.label ?? r.nothing}
                            </button>
                          )}
                        </td>
                        <td className={TONES[r.state]}>{words[r.state]}</td>
                      </tr>
                    );
                  })}
                </Fragment>
              );
            }))}
          </tbody>
        </table>
      </div>
      {said && <p className={said.bad ? "note tone red" : "note tone green"} role={said.bad ? "alert" : "status"}>{said.text}</p>}
      {writable && (
        <div className="buttons">
          <button type="submit" className="primary" disabled={busy || touched.length === 0}>{labels.save}</button>
        </div>
      )}
    </form>
  );
}
