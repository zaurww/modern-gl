/** A report page: reads `/api` for its address, keeps the period in the address (back works). */
import { useEffect, useState, type ReactNode } from "react";
import { companyPath, type Period } from "./address.ts";
import { load, Problem, type Answer } from "./api.ts";
import { PeriodBar } from "./PeriodBar.tsx";
import { Main, Shell } from "./Shell.tsx";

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

type Props<T extends Answer> = {
  company: string;
  page: string;
  keep: Record<string, string>; // what the page keeps in its address besides the period
  title: (data: T) => string;
  children: (data: T) => ReactNode;
};

export function Report<T extends Answer>({ company, page, keep, title, children }: Props<T>) {
  const [search, go] = useAddress();
  const [data, setData] = useState<T | null>(null);
  const [problem, setProblem] = useState<Problem | null>(null);
  useEffect(() => {
    const request = new AbortController();
    load(location.pathname, search, request.signal).then(
      (answer) => {
        setData(answer as T);
        setProblem(null);
        document.title = title(answer as T);
        document.documentElement.lang = answer.language;
      },
      (e) => {
        if (!request.signal.aborted) setProblem(e instanceof Problem ? e : new Problem(String(e), {}));
      },
    );
    return () => request.abort();
    // `title` is the page's own function: a new one each render, the same words
  }, [search]);
  if (problem) {
    return (
      <Main title={problem.labels.failed ?? "Modern GL"} subtitle={problem.message}>
        <a href="/">{problem.labels.allCompanies ?? "Modern GL"}</a>
      </Main>
    );
  }
  if (!data) return null; // the first answer comes within a moment; an empty page does not flicker
  const address = (period: Period) => companyPath(company, page, { ...keep, ...period });
  const { period, labels } = data;
  return (
    <Shell company={data.company} many={data.many} period={period} labels={labels}
      title={title(data)} subtitle={`${period.from} — ${period.to}`}>
      <PeriodBar data={data} address={address} onChange={(next) => go(address(next))} />
      {children(data)}
    </Shell>
  );
}
