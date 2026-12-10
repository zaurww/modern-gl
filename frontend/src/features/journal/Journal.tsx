/** «Журнал»: the documents of the period; the search shows as you type (`answers.documents`). */
import { useEffect, useRef, useState } from "react";
import { amount } from "../../shared/lib/amount.ts";
import { companyPath } from "../../shared/lib/address.ts";
import type { Journal } from "./api.ts";
import type { Tools } from "../../shared/ui/Report.tsx";
import { day } from "../../shared/lib/day.ts";

const PAUSE_MS = 250; // a word typed is one request, not one per letter

export function Search({ data, tools }: { data: Journal; tools: Tools }) {
  const [text, setText] = useState(new URLSearchParams(location.search).get("q") ?? "");
  const timer = useRef<number>(undefined);
  useEffect(() => () => clearTimeout(timer.current), []);
  const change = (value: string) => {
    setText(value);
    clearTimeout(timer.current);
    // typing is one step of history: «back» leaves the journal, not a letter
    timer.current = window.setTimeout(() => tools.go(tools.address({ q: value }), true), PAUSE_MS);
  };
  return (
    <input className="search" type="search" placeholder={data.labels.search} aria-label={data.labels.search}
      value={text} onChange={(e) => change(e.target.value)} />
  );
}

export function JournalTable({ data }: { data: Journal }) {
  const { labels } = data;
  if (!data.documents.length) return <p className="empty">{labels.nothing}</p>;
  return (
    <>
      <div className="wrap">
        <table className="full">
          <thead>
            <tr>
              {[labels.number, labels.date, labels.memo, labels.status].map((name) => <th key={name}>{name}</th>)}
              <th className="num">{labels.sum}</th>
            </tr>
          </thead>
          <tbody>
            {data.documents.map((doc) => (
              <tr key={doc.number} className={doc.draft ? "" : "done"}>
                <td><a className="link" href={companyPath(data.company, `doc/${doc.number}`)}>{doc.number}</a></td>
                <td className="day">{day(doc.date)}</td>
                <td>{doc.memo}</td>
                <td>{doc.draft && <span className="dot">● </span>}{doc.status}</td>
                <td className="num">{amount(doc.total)}</td>
              </tr>
            ))}
          </tbody>
        </table>
      </div>
      {data.left_out > 0 && <p className="note">{labels.leftOut.replace("{n}", String(data.left_out))}</p>}
    </>
  );
}
