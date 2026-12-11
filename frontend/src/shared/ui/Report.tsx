/** A report page: reads `/api` for its address, keeps the period in the address (back works). */
import { useEffect, useState, type ReactNode } from "react";
import { companyPath, type Period } from "../lib/address.ts";
import type { Answer } from "../api/answer.ts";
import { getPage, Problem } from "../api/http.ts";
import { PeriodBar } from "./PeriodBar.tsx";
import { describe } from "../lib/period.ts";
import { Main, Shell } from "./Shell.tsx";

/** Goes to an address of the same page: a new step of history, or (`replace`) the same one. */
export type Go = (to: string, replace?: boolean) => void;

function useAddress(): [string, Go] {
  const [search, setSearch] = useState(location.search);
  useEffect(() => {
    const back = () => setSearch(location.search);
    addEventListener("popstate", back);
    return () => removeEventListener("popstate", back);
  }, []);
  const go: Go = (to, replace = false) => {
    if (replace) history.replaceState(null, "", to);
    else history.pushState(null, "", to);
    setSearch(location.search);
  };
  return [search, go];
}

export type Tools = {
  address: (query: Record<string, string>) => string; // this page, its period and `query`
  go: Go;
};

type Props<T extends Answer> = {
  company: string;
  page: string;
  current: string; // the section of the sidebar (`nav`) the page is in
  bar: "period" | "dates" | "none"; // "dates": the period without the book
  title: (data: T) => string;
  subtitle?: (data: T) => string;
  barExtra?: (data: T, tools: Tools) => ReactNode;
  action?: (data: T) => ReactNode;
  narrow?: boolean; // a list of short columns only (`Shell`)
  children: (data: T, reload: () => void) => ReactNode; // reload: read the page again
};

export function Report<T extends Answer>(props: Props<T>) {
  const { company, page, current, bar, title } = props;
  const [search, go] = useAddress();
  const [data, setData] = useState<T | null>(null);
  const [problem, setProblem] = useState<Problem | null>(null);
  const [round, setRound] = useState(0); // a new one — the page read again (after a change)
  useEffect(() => {
    const request = new AbortController();
    getPage<Answer>(location.pathname, search, request.signal).then(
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
  }, [search, round]);
  if (problem) {
    return (
      <Main title={problem.labels.failed ?? "Modern GL"} subtitle={problem.message}>
        <a href="/">{problem.labels.allCompanies ?? "Modern GL"}</a>
      </Main>
    );
  }
  if (!data) return null; // the first answer comes within a moment; an empty page does not flicker
  const { period, labels } = data;
  const address = (query: Record<string, string>) => {
    // what the address already keeps (the account, the search), the period, then `query`;
    // an empty value leaves the address
    const all = { ...Object.fromEntries(new URLSearchParams(location.search)), ...period, ...query };
    return companyPath(company, page, Object.fromEntries(Object.entries(all).filter(([, v]) => v)));
  };
  const toPeriod = (next: Period) => address(next);
  const subtitle = props.subtitle?.(data) ?? describe(period, data.calendar.months, labels.quarterLong);
  return (
    <Shell company={data.company} many={data.many || data.writable} period={period} labels={labels} nav={data.nav} current={current}
      title={title(data)} subtitle={subtitle} action={props.action?.(data)} narrow={props.narrow}>
      {bar !== "none" && (
        <PeriodBar data={data} book={bar === "period"} onChange={(next) => go(toPeriod(next))}>
          {props.barExtra?.(data, { address, go })}
        </PeriodBar>
      )}
      {props.children(data, () => setRound((n) => n + 1))}
    </Shell>
  );
}
