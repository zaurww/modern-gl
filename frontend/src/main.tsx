/** The trial balance page in React (D-new); the other pages are still the server's. */
import { StrictMode, useEffect, useState } from "react";
import { createRoot } from "react-dom/client";
import { companyOf, companyPath, type Period } from "./address.ts";
import { Problem, trialBalance, type TrialBalance } from "./api.ts";
import { PeriodBar } from "./PeriodBar.tsx";
import { Main, Shell } from "./Shell.tsx";
import { TrialBalanceTable } from "./TrialBalance.tsx";

function useAddress(): [string, (to: string) => void] {
  const [search, setSearch] = useState(location.search);
  useEffect(() => {
    const back = () => setSearch(location.search);
    addEventListener("popstate", back);
    return () => removeEventListener("popstate", back);
  }, []);
  const go = (to: string) => {
    history.pushState(null, "", to);
    setSearch(location.search);
  };
  return [search, go];
}

function TrialBalancePage({ company }: { company: string }) {
  const [search, go] = useAddress();
  const [data, setData] = useState<TrialBalance | null>(null);
  const [problem, setProblem] = useState<Problem | null>(null);
  useEffect(() => {
    const request = new AbortController();
    trialBalance(company, search, request.signal).then(
      (answer) => {
        setData(answer);
        setProblem(null);
        document.title = answer.labels.osv;
        document.documentElement.lang = answer.language;
      },
      (e) => {
        if (!request.signal.aborted) setProblem(e instanceof Problem ? e : new Problem(String(e), {}));
      },
    );
    return () => request.abort();
  }, [company, search]);
  if (problem) {
    return (
      <Main title={problem.labels.failed ?? "Modern GL"} subtitle={problem.message}>
        <a href="/">{problem.labels.allCompanies ?? "Modern GL"}</a>
      </Main>
    );
  }
  if (!data) return null; // the first answer comes within a moment; an empty page does not flicker
  const change = (period: Period) => go(companyPath(company, "osv", period));
  const { period, labels } = data;
  return (
    <Shell company={data.company} many={data.many} period={period} labels={labels}
      title={labels.osv} subtitle={`${period.from} — ${period.to}`}>
      <PeriodBar data={data} onChange={change} />
      <TrialBalanceTable data={data} />
    </Shell>
  );
}

const company = companyOf(location.pathname);
createRoot(document.getElementById("root")!).render(
  <StrictMode>{company !== null && <TrialBalancePage company={company} />}</StrictMode>,
);
