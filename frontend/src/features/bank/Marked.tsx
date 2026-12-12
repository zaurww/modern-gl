/** Over a statement's lines (D256, D243): the search — «azersun 1500», «-AA» — with what it
 * found summed and «Отметить найденные»; «Отмечено: N» — what is done with the ticked lines,
 * one menu: posting and back to drafts, another bank account, another account of the lines,
 * counterparty, kind, expense item or contract, deleting (Del) — «Geri al» takes back what
 * can be; a deleted line restored or said a duplicate. A change asks in the menu's
 * own panel; all the marked or none. */
import { useEffect, useState, type ReactNode } from "react";
import { Problem } from "../../shared/api/http.ts";
import { More, type MoreItem } from "../../shared/ui/More.tsx";
import { Picker } from "../../shared/ui/Picker.tsx";
import { answerIban, answerText, lineAccounts, lineValues, type LineAccount, type LineValue, type OneStatement } from "./api.ts";
import { AccountChoice } from "./Choice.tsx";
import { directoryValues, markedDirectories, type Directories, type MarkedChange } from "./markedApi.ts";
import { lineKey, type Marked } from "./useMarked.ts";

type PanelProps = { data: OneStatement; marked: Marked; close: () => void };
const label = (item: { label: string }) => item.label;

/** A change of the marked asked in the menu's panel: its cells, «Отмена» and «Применить». */
function Panel(props: PanelProps & { hint: string; change: MarkedChange | null; children: ReactNode }) {
  const { data: { labels }, marked, close, change } = props;
  const [busy, setBusy] = useState(false);
  const [problem, setProblem] = useState("");
  const apply = () => {
    if (!change) return;
    setBusy(true);
    marked.change(change).then(close, (e) => {
      setBusy(false);
      setProblem(labels.notChanged.replace("{e}", e instanceof Problem ? e.message : String(e)));
    });
  };
  return (
    <form className="ask" onSubmit={(e) => (e.preventDefault(), apply())}>
      {props.children}
      <p className="hint">{labels.markedHint.replace("{n}", String(marked.numbers.length))} {props.hint}</p>
      {problem && <p className="check bad" role="alert">{problem}</p>}
      <div className="buttons">
        <button type="button" className="plain" onClick={close}>{labels.cancel}</button>
        <button type="submit" className="primary" data-apply disabled={busy || !change}>{labels.apply}</button>
      </div>
    </form>
  );
}

/** After a choice the focus goes to «Применить»: Enter applies. */
const toApply = () => requestAnimationFrame(() => document.querySelector<HTMLElement>(".more [data-apply]")?.focus());

function Counterparty(props: PanelProps) {
  const { data, data: { labels, company } } = props;
  const kind = data.entry?.counterpartyKind ?? null;
  const [value, setValue] = useState<LineValue | null>(null);
  if (kind === null) return null;
  return (
    <Panel {...props} hint="" change={value && { action: "counterparty", value: value.id }}>
      <Picker<LineValue> value={value} shown={label} label={labels.counterparty} placeholder={labels.counterparty}
        nothing={labels.noMatches} load={(q, signal) => lineValues(company, kind, q, signal)}
        onPick={setValue} onDone={toApply} />
    </Panel>
  );
}

function Kind(props: PanelProps) {
  const { data: { labels, marked: frame } } = props;
  const [kind, setKind] = useState("");
  return (
    <Panel {...props} hint={labels.markedKindHint} change={kind ? { action: "kind", value: kind } : null}>
      <select autoFocus aria-label={labels.operationKind} value={kind} onChange={(e) => (setKind(e.target.value), toApply())}>
        <option value="">{labels.operationKind}</option>
        {frame?.kinds.map((k) => <option key={k.kind} value={k.kind}>{k.label}</option>)}
      </select>
    </Panel>
  );
}

/** What the marked lines have: the directories of their accounts, the accounts themselves. */
function useOffered({ data, marked }: PanelProps) {
  const [offered, setOffered] = useState<Directories | null>(null);
  useEffect(() => {
    markedDirectories(data.company, data.account.key, marked.numbers).then(
      setOffered, () => setOffered({ directories: [], owner: null, accounts: [] }));
  }, []);
  return offered;
}

/** An element of a directory of the lines' accounts: an expense item, a contract. */
function Value(props: PanelProps) {
  const { data: { labels, company } } = props;
  const offered = useOffered(props);
  const [chosen, setKind] = useState<number | null>(null);
  const [value, setValue] = useState<LineValue | null>(null);
  if (!offered) return null;
  const kind = chosen ?? offered.directories[0]?.kind ?? null;
  if (kind === null) return <div className="ask"><p>{labels.markedNoDirectories}</p></div>;
  return (
    <Panel {...props} hint={labels.markedValueHint} change={value && { action: "value", value: value.id }}>
      {offered.directories.length > 1 && (
        <select aria-label={labels.directory} value={kind} onChange={(e) => (setKind(Number(e.target.value)), setValue(null))}>
          {offered.directories.map((d) => <option key={d.kind} value={d.kind}>{d.name}</option>)}
        </select>
      )}
      <Picker<LineValue> key={kind} value={value} shown={label} label={labels.element}
        placeholder={offered.directories.find((d) => d.kind === kind)?.name ?? labels.element} nothing={labels.noMatches}
        load={(q, signal) => directoryValues(company, kind, offered.owner, q, signal)} onPick={setValue} onDone={toApply} />
    </Panel>
  );
}

/** The lines on one account go to another: a fee loaded on the wrong account. */
function Account(props: PanelProps) {
  const { data: { labels, company }, data } = props;
  const offered = useOffered(props);
  const [chosen, setOld] = useState<number | null>(null);
  const [next, setNext] = useState<LineAccount | null>(null);
  if (!offered) return null;
  const old = chosen ?? offered.accounts[0]?.id ?? null;
  // the marked have no account yet (drafts that ask for one): it is given to them all
  const change: MarkedChange | null = !next ? null
    : old === null ? { action: "line-account", value: next.account }
    : next.account !== old ? { action: "account", value: [old, next.account] } : null;
  return (
    <Panel {...props} hint="" change={change}>
      {old !== null && (
        <select aria-label={labels.accountNow} title={labels.accountNow} value={old} onChange={(e) => setOld(Number(e.target.value))}>
          {offered.accounts.map((a) => <option key={a.id} value={a.id}>{a.label}</option>)}
        </select>
      )}
      <Picker<LineAccount> value={next} shown={label} detail={(a) => a.group} label={labels.newAccount} placeholder={labels.newAccount}
        nothing={labels.noMatches} onPick={setNext} onDone={toApply}
        load={async (q, signal) => (await lineAccounts(company, data.account.key, q, signal)).filter((a) => a.bank === null)} />
    </Panel>
  );
}

/** Lines entered on the wrong bank account go to another one of its currency. */
function Move(props: PanelProps) {
  const { data: { labels, marked: frame } } = props;
  const [target, setTarget] = useState("");
  return (
    <Panel {...props} hint="" change={target ? { action: "move", value: target } : null}>
      <select autoFocus aria-label={labels.chooseAccount} value={target} onChange={(e) => (setTarget(e.target.value), toApply())}>
        <option value="">{labels.chooseAccount}</option>
        {frame?.targets.map((t) => <option key={t.key} value={t.key}>{t.title}</option>)}
      </select>
    </Panel>
  );
}

function items(data: OneStatement, marked: Marked): MoreItem[] {
  const { labels } = data;
  const ask = (Change: (props: PanelProps) => ReactNode) => (close: () => void) => <Change data={data} marked={marked} close={close} />;
  const operations: MoreItem[] = [
    { label: labels.markedPost, run: () => marked.run("post") },
    { label: labels.markedUnpost, run: () => marked.run("unpost") },
    { label: labels.markedChecked, run: () => marked.run("checked") },
    ...(data.marked?.targets.length ? [{ label: labels.markedMove, ask: ask(Move) }] : []),
    { label: labels.markedAccount, ask: ask(Account) },
    { label: labels.markedCounterparty, ask: ask(Counterparty) },
    { label: labels.markedKind, ask: ask(Kind) },
    { label: labels.markedValue, ask: ask(Value) },
    { label: labels.markedDelete, run: () => marked.run("remove") },
    { label: labels.markedDuplicates, run: () => marked.run("duplicates") },
  ];
  const removed: MoreItem[] = [
    { label: labels.restoreMarked, run: () => marked.removed("restore") },
    { label: labels.isDuplicate, run: () => marked.removed("duplicate") },
    { label: labels.notDuplicate, run: () => marked.removed("missing") },
  ];
  const notThis: MoreItem = { label: labels.markedNotThis, run: () => marked.run("not-this") };
  return [...(marked.numbers.length ? operations : []), ...(marked.removals.length ? removed : []), notThis];
}

/** What to do about the cause shown; an account transfers wait for is answered here, once —
 * and what the lines with some words in their purpose are (D305). */
function CauseHint({ data, marked, hint }: { data: OneStatement; marked: Marked; hint: NonNullable<OneStatement["hints"]>[string] }) {
  const { labels, company, account } = data;
  const [words, setWords] = useState("");
  return (
    <div className="note cause">
      <p>{hint.text}</p>
      {hint.words && data.writable && (
        <p className="bar">
          <input className="search" value={words} placeholder={labels.textWords} aria-label={labels.textWords} onChange={(e) => setWords(e.target.value)} />{" "}
          <AccountChoice labels={{ ...labels, chooseLineAccount: labels.textWhat }} account="" disabled={words.trim().length < 3}
            load={(q, signal) => lineAccounts(company, account.key, q, signal)}
            onPick={(chosen) => void answerText(company, account.key, words, chosen).then((done) => { setWords(""); marked.done(done); }, marked.failed)} />
        </p>
      )}
      {hint.ibans?.map((x) => (
        <p key={x.iban} className="iban">
          <strong>{x.iban}</strong> <span>{labels.ibanLines.replace("{n}", String(x.n))}</span>{" "}
          {data.writable && (
            <AccountChoice labels={{ ...labels, chooseLineAccount: labels.ibanWhat }} account=""
              load={(q, signal) => lineAccounts(company, account.key, q, signal)}
              onPick={(chosen) => void answerIban(company, account.key, x.iban, chosen).then(marked.done, marked.failed)} />
          )}
        </p>
      ))}
    </div>
  );
}

export function MarkedBar({ data, marked }: { data: OneStatement; marked: Marked }) {
  const { labels } = data;
  const { ticks, said, found } = marked;
  const toTick = marked.shown.map(lineKey).filter((k) => k !== null && !ticks.has(k)) as string[];
  return (
    <>
      <div className="bar">
        <input type="search" className="search" value={marked.query} placeholder={labels.lineSearch} title={labels.lineSearchHint}
          aria-label={labels.lineSearch} onChange={(e) => marked.search(e.target.value)}
          onKeyDown={(e) => e.key === "Escape" && marked.search("")} />
        {marked.only && (
          <span className="hint">
            {labels.onlyShown} <strong>{labels[`cause.${marked.only}`]} — {marked.shown.length}</strong>{" "}
            <button type="button" className="add" onClick={marked.showAll}>{labels.showAllLines}</button>
          </span>
        )}
        {found && <span className="hint">{found.summary}</span>}
        {found && data.writable && toTick.length > 0 && (
          <button type="button" className="add" onClick={() => ticks.add(toTick)}>
            {labels.tickFound.replace("{n}", String(toTick.length))}
          </button>
        )}
        {ticks.count > 0 && (
          <>
            <More label={labels.markedCount.replace("{n}", String(ticks.count))}
              text={labels.markedCount.replace("{n}", String(ticks.count))} items={items(data, marked)} />
            <button type="button" className="add" onClick={ticks.clear}>{labels.unmark}</button>
          </>
        )}
      </div>
      {marked.only && data.hints?.[marked.only] && <CauseHint data={data} marked={marked} hint={data.hints[marked.only]!} />}
      {said && (
        <p className={said.bad ? "note tone red said" : "note said"} role={said.bad ? "alert" : "status"}>
          {said.text}
          {said.undo && <button type="button" className="add" onClick={marked.undo}>{labels.undo}</button>}
        </p>
      )}
    </>
  );
}
