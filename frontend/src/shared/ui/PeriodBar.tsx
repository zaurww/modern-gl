/** The period and the book; a change shows at once (D127), without reloading the page. */
import type { MouseEvent, ReactNode } from "react";
import { yearOf, type Period } from "../lib/address.ts";
import type { Answer } from "../api/answer.ts";

type Props = {
  data: Answer;
  book: boolean; // the journal lists every book's documents: no choice of a book
  address: (period: Period) => string;
  onChange: (period: Period) => void;
  children?: ReactNode;
};

export function PeriodBar({ data, book, address, onChange, children }: Props) {
  const { period, labels } = data;
  const step = (by: number, label: string) => {
    const next = yearOf(period, by);
    const go = (e: MouseEvent) => {
      e.preventDefault();
      onChange(next);
    };
    return <a className="step" href={address(next)} onClick={go}>{label}</a>;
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
      {book && data.books.length > 0 && (
        <select aria-label={labels.book} value={period.book} onChange={(e) => onChange({ ...period, book: e.target.value })}>
          {data.books.map((b) => <option key={b.code} value={b.code}>{b.name}</option>)}
        </select>
      )}
      {children}
    </form>
  );
}
