/** «Выписка из файла» (D146, D269): the bank's files chosen or dropped, each going to an
 * account (known by its IBAN, or chosen once); what each line becomes, before anything is
 * written — the lines to check first, with why; a tick leaves a line out — shown at once,
 * the balances follow. «Провести» writes the lines ticked — the one button; drafts only —
 * in «⋯»; then each line links to its document and «Готово» opens the account loaded.
 * The server decides everything: the page asks again whenever a choice changes. */
import { useEffect, useRef, useState, type DragEvent } from "react";
import type { Answer } from "../../shared/api/answer.ts";
import { Problem } from "../../shared/api/http.ts";
import { companyPath } from "../../shared/lib/address.ts";
import { More } from "../../shared/ui/More.tsx";
import { HeaderAction } from "../../shared/ui/Shell.tsx";
import { Rows } from "./ImportRows.tsx";
import { tickedRows } from "./tickedRows.ts";
import { NewAccountCard } from "./NewAccount.tsx";
import { loadRates } from "./settingsApi.ts";
import { sentParts } from "./splitApi.ts";
import { checkFiles, loadFiles, type FileRow, type FilesAnswer, type FilesRequest, type NewAccount, type SentFile } from "./api.ts";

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
const takenOf = (seen: FilesAnswer) => seen.rows.filter((r) => r.ticked).map((r) => r.reference);

export function BankFile({ data }: { data: Answer }) {
  const { labels, company } = data;
  const account = new URLSearchParams(location.search).get("account") ?? "";
  const [request, setRequest] = useState<FilesRequest | null>(null);
  const [seen, setSeen] = useState<FilesAnswer | null>(null);
  const [busy, setBusy] = useState(false);
  const [problem, setProblem] = useState("");
  const [making, setMaking] = useState<FileRow | null>(null); // the line whose own account is made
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
    setRequest({ files: await Promise.all([...list].map(sent)), account });
  };
  const change = (next: Partial<FilesRequest>) =>
    request && seen && setRequest({ ...request, places: placesOf(seen), take: takenOf(seen), ...next });
  /** A tick shown at once; the balances it changes are asked quietly. */
  const tick = (on: boolean, reference?: string) => {
    if (!request || !seen) return;
    const next = tickedRows(seen, on, reference);
    quiet.current = true;
    setSeen(next);
    setRequest({ ...request, places: placesOf(next), take: takenOf(next) });
  };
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
      setSeen(await loadFiles(company, { ...request, places: placesOf(seen), take: takenOf(seen), post }));
      setProblem("");
    } catch (e) {
      setProblem(e instanceof Problem ? e.message : String(e));
    }
    setBusy(false);
  };

  if (!request) return <Drop labels={labels} busy={busy} onFiles={(list) => void choose(list)} />;
  const written = Boolean(seen?.written);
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
            <button type="button" className="primary" disabled={busy || !seen?.canWrite} onClick={() => void write(true)}>
              {labels.post}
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
          {seen.rows.length > 0 && (
            <Rows rows={seen.rows} labels={labels} company={company} disabled={busy}
              onTick={(reference, on) => tick(on, reference)} onTickAll={(on) => tick(on)}
              onOwnAccount={seen.newAccount ? setMaking : undefined}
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
