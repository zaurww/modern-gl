/** «Выписка из файла» (D146, D269): the bank's files chosen or dropped, each going to an
 * account (known by its IBAN, or chosen once); what each line becomes, before anything is
 * written — the lines to check first, with why; a tick leaves a line out. «Провести» (or
 * «Создать черновики») writes the lines ticked; then each line links to its document.
 * The server decides everything: the page asks again whenever a choice changes. */
import { useEffect, useState, type DragEvent } from "react";
import type { Answer } from "../../shared/api/answer.ts";
import { Problem } from "../../shared/api/http.ts";
import { amount } from "../../shared/lib/amount.ts";
import { companyPath } from "../../shared/lib/address.ts";
import { checkFiles, loadFiles, type FileRow, type FilesAnswer, type FilesRequest, type SentFile } from "./api.ts";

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

  useEffect(() => {
    if (!request) return;
    const asked = new AbortController();
    setBusy(true);
    checkFiles(company, request, asked.signal).then(
      (answer) => {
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
  const write = async (post: boolean) => {
    if (!request || !seen) return;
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
        {written ? (
          <a className="primary" href={companyPath(company, "bank")}>{labels.done}</a>
        ) : (
          <>
            <button type="button" className="plain" disabled={busy || !seen?.canWrite} onClick={() => void write(false)}>
              {labels.makeDrafts}
            </button>
            <button type="button" className="primary" disabled={busy || !seen?.canWrite} onClick={() => void write(true)}>
              {labels.post}
            </button>
          </>
        )}
      </div>
      {problem && <p className="note tone red" role="alert">{problem}</p>}
      {seen && (
        <>
          {[...seen.errors].map((text) => <p key={text} className="note tone red">{text}</p>)}
          {seen.notes.map((text) => <p key={text} className="note tone amber">{text}</p>)}
          <p className="note">{seen.summary}</p>
          {seen.rows.length > 0 && (
            <Rows rows={seen.rows} labels={labels} company={company} disabled={busy}
              onTick={(reference, on) => {
                const taken = takenOf(seen).filter((r) => r !== reference);
                change({ take: on ? [...taken, reference] : taken });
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

type RowsProps = {
  rows: FileRow[];
  labels: Labels;
  company: string;
  disabled: boolean;
  onTick: (reference: string, on: boolean) => void;
};

function Rows({ rows, labels, company, disabled, onTick }: RowsProps) {
  return (
    <div className="wrap">
      <table className="full">
        <thead>
          <tr>
            <th /><th>{labels.date}</th><th>{labels.counterparty}</th><th>{labels.vat}</th>
            <th className="num">{labels.moneyIn}</th><th className="num">{labels.moneyOut}</th>
            <th>{labels.becomes}</th><th>{labels.state}</th>
          </tr>
        </thead>
        <tbody>
          {rows.map((r, i) => (
            <tr key={`${r.reference}-${i}`} className={r.tone === "muted" ? "done" : ""}>
              <td className="tick">
                {r.ticked !== null && (
                  <input type="checkbox" checked={r.ticked} disabled={disabled}
                    onChange={(e) => onTick(r.reference, e.target.checked)} />
                )}
              </td>
              <td>{r.date}</td>
              <td>{r.name}</td>
              <td className="where">{r.tin}</td>
              <td className="num">{amount(r.in)}</td>
              <td className="num">{amount(r.out)}</td>
              <td>{r.becomes}</td>
              <td className={r.tone && r.tone !== "muted" ? `tone ${r.tone}` : ""}>
                {r.number !== null ? <a className="link" href={companyPath(company, `doc/${r.number}`)}>{r.state}</a> : r.state}
              </td>
            </tr>
          ))}
        </tbody>
      </table>
    </div>
  );
}
