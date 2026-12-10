/** «Курсы валют»: the company's currencies with the latest rate of each; the Central Bank's
 * rates (cbar.az) loaded for the days of the page's period that lack one — a request a day,
 * the page says how far it is; a rate typed by hand. A page that only reads shows the rates. */
import { useEffect, useState } from "react";
import { Problem } from "../../shared/api/http.ts";
import { day } from "../../shared/lib/day.ts";
import { HeaderAction } from "../../shared/ui/Shell.tsx";
import { loadRates, ratesProgress, setRate, type RatesPage } from "./settingsApi.ts";

type Said = { text: string; bad?: boolean };

/** While loading: the server's step («Курсы ЦБА: 3 из 40»). */
function useStep(on: boolean, company: string) {
  const [step, setStep] = useState("");
  useEffect(() => {
    if (!on) return setStep("");
    const timer = window.setInterval(() => {
      ratesProgress(company).then((p) => setStep(p.step), () => undefined);
    }, 1000);
    return () => window.clearInterval(timer);
  }, [on, company]);
  return on ? step : "";
}

export function BankRates({ data, reload }: { data: RatesPage; reload: () => void }) {
  const { labels, company, period } = data;
  const [busy, setBusy] = useState(false);
  const [said, setSaid] = useState<Said | null>(null);
  const [typed, setTyped] = useState({ currency: data.currencies[0]?.id ?? 0, date: data.today, rate: "" });
  const step = useStep(busy, company);
  const run = (request: Promise<{ message: string }>) => {
    setBusy(true);
    request.then(
      (answer) => { setSaid({ text: answer.message }); reload(); },
      (e) => setSaid({ text: e instanceof Problem ? e.message : String(e), bad: true }),
    ).finally(() => setBusy(false));
  };
  if (!data.currencies.length) return <p className="empty">{labels.noCurrencies}</p>;
  return (
    <>
      {data.writable && (
        <HeaderAction>
          <button type="button" className="primary" disabled={busy || data.toLoad === 0}
            onClick={() => run(loadRates(company, { from: period.from, to: period.to }))}>{labels.loadRates}</button>
        </HeaderAction>
      )}
      {busy && step ? <p className="note" role="status">{step}</p>
        : said ? <p className={said.bad ? "note tone red" : "note tone green"} role={said.bad ? "alert" : "status"}>{said.text}</p>
        : <p className={data.toLoad ? "note tone amber" : "note"}>
            {data.toLoad ? labels.ratesToLoad.replace("{n}", String(data.toLoad)) : labels.ratesLoaded}
          </p>}
      {data.needed > 0 && <p className="note tone amber">{labels.ratesNeeded.replace("{n}", String(data.needed))}</p>}
      <div className="wrap">
        <table className="full list">
          <thead>
            <tr><th>{labels.rateCurrency}</th><th className="num">{labels.rateValue}</th><th>{labels.date}</th><th>{labels.rateSource}</th></tr>
          </thead>
          <tbody>
            {data.currencies.map((c) => (
              <tr key={c.id}>
                <td className="grow">{c.code}<span className="where"> · {c.name}</span></td>
                <td className="num">{c.rate}</td>
                <td className={c.date ? "" : "where"}>{c.date ? day(c.date) : labels.noRate}</td>
                <td className="where">{c.source}</td>
              </tr>
            ))}
          </tbody>
        </table>
      </div>
      {data.writable && (
        <form className="bar closing rate" onSubmit={(e) => { e.preventDefault(); run(setRate(company, typed)); }}>
          <span className="grow">{labels.rateByHand}</span>
          <select aria-label={labels.rateCurrency} value={typed.currency}
            onChange={(e) => setTyped({ ...typed, currency: Number(e.target.value) })}>
            {data.currencies.map((c) => <option key={c.id} value={c.id}>{c.code}</option>)}
          </select>
          <input type="date" aria-label={labels.date} max={data.today} value={typed.date}
            onChange={(e) => setTyped({ ...typed, date: e.target.value })} />
          <input className="num" aria-label={labels.rateValue} placeholder={labels.rateValue} value={typed.rate}
            onChange={(e) => setTyped({ ...typed, rate: e.target.value })} />
          <button type="submit" className="plain" disabled={busy || !typed.rate.trim()}>{labels.save}</button>
        </form>
      )}
    </>
  );
}
