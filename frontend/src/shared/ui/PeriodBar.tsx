/** The period and the book; a change shows at once (D127), without reloading the page. */
import type { ReactNode } from "react";
import type { Period } from "../lib/address.ts";
import type { Answer } from "../api/answer.ts";
import { PeriodPicker } from "./PeriodPicker.tsx";

type Props = {
  data: Answer;
  book: boolean; // the journal lists every book's documents: no choice of a book
  onChange: (period: Period) => void;
  children?: ReactNode;
};

export function PeriodBar({ data, book, onChange, children }: Props) {
  const { period, labels } = data;
  return (
    <form className="bar" onSubmit={(e) => e.preventDefault()}>
      <PeriodPicker value={period} presets={data.presets} calendar={data.calendar} labels={labels}
        onChange={(next) => onChange({ ...period, ...next })} />
      {book && data.books.length > 0 && (
        <select aria-label={labels.book} value={period.book} onChange={(e) => onChange({ ...period, book: e.target.value })}>
          {data.books.map((b) => <option key={b.code} value={b.code}>{b.name}</option>)}
        </select>
      )}
      {children}
    </form>
  );
}
