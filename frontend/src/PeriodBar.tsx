/** The period and the book; a change shows at once (D127), without reloading the page. */
import type { MouseEvent } from "react";
import { companyPath, yearOf, type Period } from "./address.ts";
import type { TrialBalance } from "./api.ts";

type Props = { data: TrialBalance; onChange: (period: Period) => void };

export function PeriodBar({ data, onChange }: Props) {
  const { period, labels } = data;
  const step = (by: number, label: string) => {
    const next = yearOf(period, by);
    const go = (e: MouseEvent) => {
      e.preventDefault();
      onChange(next);
    };
    return <a className="step" href={companyPath(data.company, "osv", next)} onClick={go}>{label}</a>;
  };
  const date = (part: "from" | "to") => (
    <input
      type="date"
      aria-label={labels.period}
      value={period[part]}
      onChange={(e) => {
        // a year typed digit by digit passes 0002, 0020, 0202 on the way
        if (Number(e.target.value.slice(0, 4)) >= 1000) onChange({ ...period, [part]: e.target.value });
      }}
    />
  );
  return (
    <form className="bar" onSubmit={(e) => e.preventDefault()}>
      {step(-1, "‹")}
      {date("from")}
      {date("to")}
      {step(1, "›")}
      {data.books.length > 0 && (
        <select aria-label={labels.book} value={period.book} onChange={(e) => onChange({ ...period, book: e.target.value })}>
          {data.books.map((b) => <option key={b.code} value={b.code}>{b.name}</option>)}
        </select>
      )}
    </form>
  );
}
