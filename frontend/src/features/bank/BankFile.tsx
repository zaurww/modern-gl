/** «Выписка из файла» (D146, D269): the bank's files chosen or dropped, each going to an
 * account (known by its IBAN, or chosen once); what the lines become, before anything is
 * written — looked through by counterparty (`Review`, D293): the few to check first, with
 * why, one decision for all of a counterparty's lines; «по строкам» — every line, to leave
 * one out or split it. «Провести» writes the lines taken — the one button; drafts only —
 * in «⋯»; then each line links to its document and «Готово» opens the account loaded.
 * The server decides everything: the page asks again whenever a choice changes. */
import { useEffect, useRef, useState, type DragEvent } from "react";
import type { Answer } from "../../shared/api/answer.ts";
import { Problem } from "../../shared/api/http.ts";
import { companyPath } from "../../shared/lib/address.ts";
import { More } from "../../shared/ui/More.tsx";
import { HeaderAction } from "../../shared/ui/Shell.tsx";
import { Rows } from "./ImportRows.tsx";
import { NewAccountCard } from "./NewAccount.tsx";
import { NewKind } from "./NewKind.tsx";
import { Review } from "./Review.tsx";
import { setFolder } from "./reviewApi.ts";
import { undecided, withAccount, withKind, withLeft, type Decisions } from "./reviewModel.ts";
import { loadRates } from "./settingsApi.ts";
import { sentParts } from "./splitApi.ts";
import { checkFiles, lineAccounts, loadFiles, type FileRow, type FilesAnswer, type FilesRequest, type NewAccount, type SentFile } from "./api.ts";

/** The new account a line lacks, as its IBAN says: a currency named — a currency account. */
function startOf(row: FileRow, byIban: Record<string, string>): Partial<NewAccount> {
  const currency = row.ownCurrency && row.ownCurrency !== "AZN" ? byIban[row.ownCurrency] ?? "" : "";
  return { iban: row.ownIban ?? "", kind: row.ownCurrency && row.ownCurrency !== "AZN" ? "currency" : "current", currency };
}

/** The bytes of a file as base64: JSON is the one way to the server. */
async function sent(file: File): Promise<SentFile> {
  const bytes = new Uint8Array(await file.arrayBuffer());
  let text = "";
  for (let i = 0; i < bytes.length; i += 0x8000) text += String.fromCharCode(...bytes.subarray(i, i + 0x8000));
  return { name: file.name, data: btoa(text) };
}

const placesOf = (seen: FilesAnswer) => Object.fromEntries(seen.files.map((f) => [f.iban, f.chosen ?? ""]));
/** The lines to load: every one that can be, but those left out. */
const takenOf = (seen: FilesAnswer, d: Decisions) =>
  seen.rows.filter((r) => r.ticked !== null && !d.left.has(r.reference)).map((r) => r.reference);
/** What a request says of the files as the person left them: the accounts, the lines taken,
 * what was said by counterparty (D293). */
const saidOf = (seen: FilesAnswer, d: Decisions) => ({
  places: placesOf(seen), take: takenOf(seen, d), kinds: d.kinds, accounts: d.accounts, confirmed: [...d.confirmed],
});

export function BankFile({ data }: { data: Answer }) {
  const { labels, company } = data;
  const account = new URLSearchParams(location.search).get("account") ?? "";
  const [request, setRequest] = useState<FilesRequest | null>(null);
  const [seen, setSeen] = useState<FilesAnswer | null>(null);
  const [busy, setBusy] = useState(false);
  const [problem, setProblem] = useState("");
  const [making, setMaking] = useState<FileRow | null>(null); // the line whose own account is made
  const [decisions, setDecisions] = useState<Decisions>(undecided);
  const [byLine, setByLine] = useState(false); // every line, not the counterparties
  const [adding, setAdding] = useState<{ key: string; nature: { kind: string; label: string } } | null>(null);
  const order = useRef(new Map<string, number>()); // the lines as first shown: an answer moves none
  const quiet = useRef(false); // the next check is a tick's: the page does not wait for it
  const checking = useRef<AbortController | null>(null);

  useEffect(() => {
    if (!request) return;
    const asked = new AbortController();
    checking.current = asked;
    if (!quiet.current) setBusy(true);
    quiet.current = false;
    checkFiles(company, request, asked.signal).then(
      (answer) => {
        if (asked.signal.aborted) return;
        setSeen(answer);
        setProblem("");
        setBusy(false);
      },
      (e) => {
        if (asked.signal.aborted) return;
        setProblem(e instanceof Problem ? e.message : String(e));
        setBusy(false);
      },
    );
    return () => asked.abort();
  }, [company, request]);

  const choose = async (list: FileList | null) => {
    if (!list?.length) return;
    setBusy(true);
    setSeen(null);
    setDecisions(undecided);
    order.current = new Map();
    // the page looks through the load by counterparty from the start: nothing answered yet
    setRequest({ files: await Promise.all([...list].map(sent)), account, confirmed: [] });
  };
  const change = (next: Partial<FilesRequest>) =>
    request && seen && setRequest({ ...request, ...saidOf(seen, decisions), ...next });
  /** A decision — a kind, an account, «all right», a line left out — shown at once; what it
   * changes (the account, the balances) the server says a moment later, quietly. */
  const decide = (next: Decisions) => {
    if (!request || !seen) return;
    setDecisions(next);
    quiet.current = true;
    setRequest({ ...request, ...saidOf(seen, next) });
  };
  const accounts = (q: string, signal: AbortSignal) =>
    seen?.listKey ? lineAccounts(company, seen.listKey, q, signal) : Promise.resolve([]);
  /** The Central Bank's rates of the days the files lack, then the files checked again. */
  const rates = async (days: string[]) => {
    setBusy(true);
    try {
      await loadRates(company, { days });
      setProblem("");
      change({});
    } catch (e) {
      setProblem(e instanceof Problem ? e.message : String(e));
      setBusy(false);
    }
  };
  const write = async (post: boolean) => {
    if (!request || !seen) return;
    checking.current?.abort(); // a tick's check on its way: its answer is late
    setBusy(true);
    try {
      setSeen(await loadFiles(company, { ...request, ...saidOf(seen, decisions), post }));
      setProblem("");
    } catch (e) {
      setProblem(e instanceof Problem ? e.message : String(e));
    }
    setBusy(false);
  };

  if (!request) return <Drop labels={labels} busy={busy} onFiles={(list) => void choose(list)} />;
  const written = Boolean(seen?.written);
  const reviewed = !written && Boolean(seen?.groups?.length); // new lines: by counterparty first
  const tickable = (seen?.rows ?? []).filter((r) => r.ticked !== null).map((r) => r.reference);
  const taken = seen ? takenOf(seen, decisions).length : 0;
  /** The lines to tick, where each was first shown: a line answered would else jump down
   * from under the hand (the server puts the drafts first). */
  const lines = () => {
    const at = order.current;
    for (const r of seen?.rows ?? []) if (!at.has(r.reference)) at.set(r.reference, at.size);
    return [...(seen?.rows ?? [])].sort((a, b) => at.get(a.reference)! - at.get(b.reference)!)
      .map((r) => (r.ticked === null ? r : { ...r, ticked: !decisions.left.has(r.reference) }));
  };
  // whose decision a line is: a transfer, a conversion have none to take
  const groupOf = new Map((seen?.groups ?? []).flatMap((g) => (g.fixed ? [] : g.operations.map((r) => [r, g.key] as const))));
  return (
    <>
      <div className="bar">
        {seen ? (
          <Files seen={seen} labels={labels} disabled={busy || written}
            onChoose={(iban, key) => change({ places: { ...placesOf(seen), [iban]: key } })} />
        ) : (
          <span className="grow">{labels.reading}</span>
        )}
      </div>
      <HeaderAction>
        {written ? (
          <a className="primary" href={companyPath(company, seen?.account ? `bank/${seen.account}` : "bank")}>{labels.done}</a>
        ) : (
          <>
            {seen?.canWrite && !busy && <More label={labels.more} items={[{ label: labels.draftsOnly, run: () => void write(false) }]} />}
            <button type="button" className="primary" disabled={busy || !seen?.canWrite || (reviewed && !taken)} onClick={() => void write(true)}>
              {reviewed ? labels.postCount.replace("{n}", String(taken)) : labels.post}
            </button>
          </>
        )}
      </HeaderAction>
      {problem && <p className="note tone red" role="alert">{problem}</p>}
      {seen && (
        <>
          {[...seen.errors].map((text) => <p key={text} className="note tone red">{text}</p>)}
          {seen.notes.map((text) => <p key={text} className="note tone amber">{text}</p>)}
          {!written && (seen.rateDays?.length ?? 0) > 0 && (
            <p className="note">
              <button type="button" className="add" disabled={busy} onClick={() => void rates(seen.rateDays!)}>{labels.loadRates}</button>
            </p>
          )}
          <p className="note">{seen.summary}</p>
          {making && seen.newAccount && (
            <NewAccountCard key={making.ownIban} data={data} form={seen.newAccount}
              start={startOf(making, seen.newAccount.byIban ?? {})}
              onCancel={() => setMaking(null)}
              onMade={() => { setMaking(null); change({}); }} />
          )}
          {reviewed && (
            <div className="bar">
              <div className="segments" role="group">
                <button type="button" aria-pressed={!byLine} onClick={() => setByLine(false)}>{labels.byParty}</button>
                <button type="button" aria-pressed={byLine} onClick={() => setByLine(true)}>{labels.byLine}</button>
              </div>
            </div>
          )}
          {adding && (
            <NewKind company={company} nature={adding.nature} labels={labels} load={accounts} onCancel={() => setAdding(null)}
              onAdded={(kind) => {
                setAdding(null);
                decide(withKind(decisions, seen.groups ?? [], [adding.key], kind));
              }} />
          )}
          {reviewed && !byLine && (
            <Review seen={seen} labels={labels} decisions={decisions} decide={decide} loadAccounts={accounts} disabled={busy}
              onFolder={(parties, group) => void setFolder(company, parties, group).then(
                () => decide(decisions), // the accounts are the folder's now: asked again
                (e) => setProblem(e instanceof Problem ? e.message : String(e)),
              )}
              onNewKind={(key, kind) => {
                const way = seen.groups?.find((g) => g.key === key)?.direction ?? "out";
                const nature = seen.kinds?.[way].find((k) => k.kind === kind);
                if (nature) setAdding({ key, nature });
              }} />
          )}
          {seen.rows.length > 0 && (byLine || !reviewed) && (
            <Rows rows={written ? seen.rows : lines()}
              labels={labels} company={company} disabled={busy}
              onTick={(reference, on) => decide(withLeft(decisions, [reference], !on))}
              onTickAll={(on) => decide(withLeft(decisions, tickable, !on))}
              onOwnAccount={seen.newAccount ? setMaking : undefined}
              account={reviewed ? {
                can: (r) => r.ticked !== null && !r.ownIban && groupOf.has(r.reference),
                load: accounts,
                onPick: (r, a) => decide(withAccount(decisions, [groupOf.get(r.reference)!], a)),
              } : undefined}
              onSplit={(reference, parts) => {
                const splits = { ...request.splits };
                if (parts) splits[reference] = sentParts(parts);
                else delete splits[reference];
                change({ splits });
              }} />
          )}
          {seen.balances && <p className={seen.differs ? "note tone amber" : "note"}>{seen.balances}</p>}
        </>
      )}
    </>
  );
}

type Labels = Answer["labels"];

function Drop({ labels, busy, onFiles }: { labels: Labels; busy: boolean; onFiles: (list: FileList | null) => void }) {
  const [over, setOver] = useState(false);
  const dropped = (e: DragEvent) => {
    e.preventDefault();
    setOver(false);
    onFiles(e.dataTransfer.files);
  };
  return (
    <label className={over ? "drop on" : "drop"} onDragOver={(e) => { e.preventDefault(); setOver(true); }}
      onDragLeave={() => setOver(false)} onDrop={dropped}>
      <input type="file" multiple accept=".xlsx,.xlsm,.xls,.csv,.txt,.tsv" disabled={busy}
        onChange={(e) => onFiles(e.target.files)} />
      {busy ? labels.reading : labels.chooseFiles}
    </label>
  );
}

type FilesProps = { seen: FilesAnswer; labels: Labels; disabled: boolean; onChoose: (iban: string, key: string) => void };

function Files({ seen, labels, disabled, onChoose }: FilesProps) {
  return (
    <div className="files">
      {seen.files.map((f) => (
        <div key={f.iban} className="file">
          <span title={f.name}>{f.about}</span>
          <select value={f.chosen ?? ""} disabled={disabled} onChange={(e) => onChoose(f.iban, e.target.value)}>
            <option value="">{f.choices.length ? labels.chooseAccount : f.none}</option>
            {f.choices.map((c) => <option key={c.key} value={c.key}>{c.label}</option>)}
          </select>
        </div>
      ))}
    </div>
  );
}
