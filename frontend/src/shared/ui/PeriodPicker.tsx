/** The period: one field «Oktyabr 2026» with ‹ › — the same kind of period before or
 * after; a click on it opens the window (D105, as the program's `period_window`): the usual
 * periods on the left (one click), the year with its months and quarters and «Весь год»
 * (Shift+click on a month — from the period's start to it), the exact dates below. */
import { useEffect, useRef, useState, type MouseEvent } from "react";
import type { Labels } from "../api/answer.ts";
import { describe, monthBounds, quarterBounds, shift, type Calendar, type Preset, type Span } from "../lib/period.ts";

type Props = {
  value: Span;
  onChange: (period: Span) => void;
  presets: Preset[];
  calendar: Calendar;
  labels: Labels;
  disabled?: boolean;
};

export function PeriodPicker({ value, onChange, presets, calendar, labels, disabled }: Props) {
  const [open, setOpen] = useState(false);
  const box = useRef<HTMLDivElement>(null);
  useEffect(() => {
    if (!open) return;
    const away = (e: globalThis.MouseEvent) => {
      if (box.current && !box.current.contains(e.target as Node)) setOpen(false);
    };
    const esc = (e: KeyboardEvent) => e.key === "Escape" && setOpen(false);
    document.addEventListener("mousedown", away);
    document.addEventListener("keydown", esc);
    return () => {
      document.removeEventListener("mousedown", away);
      document.removeEventListener("keydown", esc);
    };
  }, [open]);
  const choose = (p: Span) => {
    setOpen(false);
    if (p.from !== value.from || p.to !== value.to) onChange(p);
  };
  return (
    <div className="period" ref={box}>
      <button type="button" className="step" title={labels.previousPeriod} disabled={disabled}
        onClick={() => choose(shift(value, -1))}>‹</button>
      <button type="button" className="field" title={labels.choosePeriod} disabled={disabled}
        aria-expanded={open} onClick={() => setOpen(!open)}>
        {describe(value, calendar.months, labels.quarterLong)}
      </button>
      <button type="button" className="step" title={labels.nextPeriod} disabled={disabled}
        onClick={() => choose(shift(value, 1))}>›</button>
      {open && <Window value={value} choose={choose} presets={presets} calendar={calendar} labels={labels} />}
    </div>
  );
}

type WindowProps = { value: Span; choose: (p: Span) => void; presets: Preset[]; calendar: Calendar; labels: Labels };

function Window({ value, choose, presets, calendar, labels }: WindowProps) {
  const [year, setYear] = useState(Number(value.to.slice(0, 4)));
  const [dates, setDates] = useState(value);
  const same = (p: Span) => p.from === value.from && p.to === value.to;
  const cell = (text: string, p: Span, title?: string, onClick?: (e: MouseEvent) => void) => (
    <button type="button" className={same(p) ? "on" : ""} title={title} key={text}
      onClick={onClick ?? (() => choose(p))}>{text}</button>
  );
  const month = (m: number) => {
    const p = monthBounds(year, m);
    return cell(calendar.monthsShort[m - 1], p, labels.extendMonth, (e) =>
      choose(e.shiftKey ? { from: p.from < value.from ? p.from : value.from, to: p.to > value.to ? p.to : value.to } : p));
  };
  return (
    <div className="period-window" role="dialog" aria-label={labels.choosePeriod}>
      <div className="presets">
        {presets.map((p) => cell(p.caption, p))}
      </div>
      <div className="year">
        <div className="head">
          <button type="button" className="step" title={labels.previousYear} onClick={() => setYear(year - 1)}>‹</button>
          <b>{year}</b>
          <button type="button" className="step" title={labels.nextYear} onClick={() => setYear(year + 1)}>›</button>
        </div>
        <div className="months">
          {[1, 2, 3, 4].map((q) => (
            <div className="row" key={q}>
              {[q * 3 - 2, q * 3 - 1, q * 3].map(month)}
              {cell(labels.quarterShort.replace("{n}", String(q)), quarterBounds(year, q))}
            </div>
          ))}
        </div>
        {cell(labels.wholeYear, { from: `${year}-01-01`, to: `${year}-12-31` })}
      </div>
      <form className="dates" onSubmit={(e) => { e.preventDefault(); if (dates.from <= dates.to) choose(dates); }}>
        <label>{labels.dateFrom}<input type="date" value={dates.from} onChange={(e) => setDates({ ...dates, from: e.target.value })} /></label>
        <label>{labels.dateTo}<input type="date" value={dates.to} onChange={(e) => setDates({ ...dates, to: e.target.value })} /></label>
        <button type="submit" className="primary" disabled={!dates.from || !dates.to || dates.from > dates.to}>{labels.ready}</button>
      </form>
    </div>
  );
}
