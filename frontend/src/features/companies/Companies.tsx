/** «Все компании»: the company files of the folder; «Новая компания» (with `--write`) — its
 * name, VÖEN, what it keeps; made, it opens. The server checks everything. */
import { useEffect, useState } from "react";
import { Problem } from "../../shared/api/http.ts";
import { companyPath } from "../../shared/lib/address.ts";
import { Main } from "../../shared/ui/Shell.tsx";
import { createCompany, readCompanies, type CompanyList, type NewCompany } from "./api.ts";

export function Companies() {
  const [data, setData] = useState<CompanyList | null>(null);
  const [failed, setFailed] = useState("");
  const [adding, setAdding] = useState(false);
  useEffect(() => {
    const request = new AbortController();
    readCompanies(request.signal).then(
      (answer) => {
        setData(answer);
        document.title = answer.labels.allCompanies;
        document.documentElement.lang = answer.language;
      },
      (e) => { if (!request.signal.aborted) setFailed(String(e instanceof Problem ? e.message : e)); },
    );
    return () => request.abort();
  }, []);
  if (failed) return <Main title="Modern GL" subtitle={failed} />;
  if (!data) return null;
  const { labels } = data;
  const action = data.writable && !adding && (
    <button type="button" className="primary" onClick={() => setAdding(true)}>{labels.newCompany}</button>
  );
  return (
    <Main title={labels.allCompanies} subtitle="" action={action}>
      {adding && <NewCompanyForm data={data} onCancel={() => setAdding(false)} />}
      {data.companies.length ? (
        <div className="list">
          {data.companies.map((c) => <a key={c.name} href={companyPath(c.name, c.page)}>{c.name}</a>)}
        </div>
      ) : !adding && <p className="empty">{labels.noCompanies}</p>}
    </Main>
  );
}

function NewCompanyForm({ data, onCancel }: { data: CompanyList; onCancel: () => void }) {
  const { labels } = data;
  const [form, setForm] = useState<NewCompany>({ name: "", tin: "", mode: "full" });
  const [busy, setBusy] = useState(false);
  const [problem, setProblem] = useState("");
  const create = async () => {
    setBusy(true);
    try {
      const made = await createCompany(form);
      location.href = companyPath(made.company, made.page);
    } catch (e) {
      setProblem(e instanceof Problem ? e.message : String(e));
      setBusy(false);
    }
  };
  return (
    <form className="card" onSubmit={(e) => { e.preventDefault(); void create(); }}>
      <label htmlFor="name">{labels.companyName}</label>
      <input id="name" autoFocus value={form.name} onChange={(e) => setForm({ ...form, name: e.target.value })} />
      <label htmlFor="tin">{labels.companyTin}</label>
      <input id="tin" inputMode="numeric" maxLength={10} value={form.tin}
        onChange={(e) => setForm({ ...form, tin: e.target.value })} />
      <p className="hint">{labels.tinHint}</p>
      <label htmlFor="mode">{labels.companyMode}</label>
      <select id="mode" value={form.mode} onChange={(e) => setForm({ ...form, mode: e.target.value as NewCompany["mode"] })}>
        <option value="full">{labels.full}</option>
        <option value="stock">{labels.stockOnly}</option>
      </select>
      {problem && <p className="note tone red" role="alert">{problem}</p>}
      <div className="buttons">
        <button type="submit" className="primary" disabled={busy || !form.name.trim()}>{labels.create}</button>
        <button type="button" className="plain" disabled={busy} onClick={onCancel}>{labels.cancel}</button>
      </div>
    </form>
  );
}
