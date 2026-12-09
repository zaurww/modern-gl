/** «Оборотно-сальдовая ведомость»: the table of `answers.trial_balance` (D127), its rows
 * opened by place — by a subconto, the corr accounts, the months (D190). */
import { useEffect, useState, type KeyboardEvent, type ReactNode } from "react";
import { amount } from "../../shared/lib/amount.ts";
import { companyPath } from "../../shared/lib/address.ts";
import type { Labels } from "../../shared/api/answer.ts";
import type { CardOf, Kind, Row, Sums, TrialBalance as Data } from "./api.ts";
import { keyOf, nodeOf, read, readKey, type Node, type Read } from "./osvTree.ts";

const PARTS = ["opening", "turnover", "closing"] as const;
const INDENT_PX = 16;

function Pairs({ sums }: { sums: Sums }) {
  return PARTS.flatMap((part) => [
    <td key={`${part}-d`} className="num">{amount(sums[part].debit)}</td>,
    <td key={`${part}-c`} className="num">{amount(sums[part].credit)}</td>,
  ]);
}

/** The chevron (Lucide «chevron-right», ISC): opens by what comes next, → / ← as in the program. */
function Toggle({ open, labels, onToggle }: { open: boolean; labels: Labels; onToggle: (open: boolean) => void }) {
  const keys = (e: KeyboardEvent) => {
    if (e.key === "ArrowRight" && !open) onToggle(true);
    else if (e.key === "ArrowLeft" && open) onToggle(false);
    else return;
    e.preventDefault();
  };
  return (
    <button type="button" className={open ? "toggle open" : "toggle"} aria-expanded={open}
      aria-label={open ? labels.collapse : labels.expand} title={open ? labels.collapse : labels.expand}
      onClick={() => onToggle(!open)} onKeyDown={keys}>
      <svg viewBox="0 0 24 24" width="14" height="14" fill="none" stroke="currentColor" strokeWidth="2"
        strokeLinecap="round" strokeLinejoin="round" aria-hidden="true"><path d="m9 18 6-6-6-6" /></svg>
    </button>
  );
}

type Tree = {
  opened: Map<string, string>; // node -> by what it is open
  reads: Map<string, Read>;
  open: (node: Node, by: string | null) => void; // null — fold
};

function useTree(data: Data): Tree {
  const [opened, setOpened] = useState(new Map<string, string>());
  const [reads, setReads] = useState(new Map<string, Read>());
  useEffect(() => {
    // every open row reads its rows for the period shown, once
    for (const [key, by] of opened) {
      const node = nodeOf(key);
      const at = readKey(data.period, node, by);
      if (reads.has(at)) continue;
      setReads((was) => new Map(was).set(at, "loading"));
      read(data.company, data.period, node, by).then((found) => setReads((was) => new Map(was).set(at, found)));
    }
  }, [opened, data, reads]);
  const open = (node: Node, by: string | null) => {
    const key = keyOf(node);
    setOpened((was) => {
      const next = new Map(was);
      if (by === null) next.delete(key);
      else next.set(key, by);
      return next;
    });
  };
  return { opened, reads, open };
}

type LineProps = {
  data: Data;
  tree: Tree;
  node: Node;
  level: number; // how deep the row stands: its indent
  label: ReactNode;
  sums: Sums;
  kinds: Kind[];
  css: string;
};

/** A row and, when it is open, the rows under it. */
function Line({ data, tree, node, level, label, sums, kinds, css }: LineProps) {
  const by = tree.opened.get(keyOf(node));
  const { labels } = data;
  const choice = by !== undefined && kinds.length > 1 && (
    <select className="by" aria-label={labels.splitBy} value={by}
      onChange={(e) => tree.open(node, e.target.value)}>
      {kinds.map((k) => <option key={k.kind} value={k.kind}>{k.name}</option>)}
    </select>
  );
  return (
    <>
      <tr className={css}>
        <td style={{ paddingLeft: 10 + level * INDENT_PX }}>
          {kinds.length > 0
            ? <Toggle open={by !== undefined} labels={labels} onToggle={(o) => tree.open(node, o ? kinds[0].kind : null)} />
            : <span className="toggle-space" />}
          {label}
          {choice}
        </td>
        <Pairs sums={sums} />
      </tr>
      {by !== undefined && <Under data={data} tree={tree} node={node} by={by} level={level + 1} />}
    </>
  );
}

function Under({ data, tree, node, by, level }: { data: Data; tree: Tree; node: Node; by: string; level: number }) {
  const found = tree.reads.get(readKey(data.period, node, by));
  const note = (text: string) => (
    <tr className="split-note"><td colSpan={7} style={{ paddingLeft: 30 + level * INDENT_PX }}>{text}</td></tr>
  );
  if (found === undefined || found === "loading") return note("…");
  if ("error" in found) return note(found.error);
  if (!found.rows.length) return note(data.labels.nothing);
  return (
    <>
      {found.rows.map((row) => {
        const child = { account: node.account, steps: [...node.steps, [by, row.value]] } as Node;
        const text = [row.code, row.name].filter(Boolean).join(" ");
        const label = <a href={cardOf(data, node.account, row.card)}>{text}</a>;
        return <Line key={keyOf(child)} data={data} tree={tree} node={child} level={level}
          label={label} sums={row} kinds={row.kinds} css="split" />;
      })}
      {found.left_out > 0 && note(data.labels.leftOut.replace("{n}", String(found.left_out)))}
    </>
  );
}

/** The card of a split row: of its counterparty (contract), in its month. */
function cardOf(data: Data, account: string, card: CardOf): string {
  const query: Record<string, string> = { account, from: card.from, to: card.to, book: data.period.book };
  if (card.subconto.length) query.subconto = JSON.stringify(card.subconto);
  return companyPath(data.company, "card", query);
}

function AccountLine({ data, tree, row }: { data: Data; tree: Tree; row: Row }) {
  const text = [row.code, row.name].filter(Boolean).join(" ");
  const card = companyPath(data.company, "card", { account: row.code, ...data.period });
  return (
    <Line data={data} tree={tree} node={{ account: row.code, steps: [] }} level={row.depth}
      label={row.code ? <a href={card}>{text}</a> : text} sums={row} kinds={row.kinds ?? []}
      css={row.group ? "group" : row.depth ? "sub" : ""} />
  );
}

export function TrialBalanceTable({ data }: { data: Data }) {
  const { labels, total } = data;
  const tree = useTree(data);
  if (!data.rows.length) return <p className="empty">{labels.nothing}</p>;
  const balanced = total.closing.debit === total.closing.credit;
  return (
    <>
      <p className={balanced ? "check ok" : "check bad"}>{balanced ? labels.balanced : labels.unbalanced}</p>
      <div className="wrap">
        <table>
          <thead>
            <tr>
              <th rowSpan={2}>{labels.account}</th>
              {[labels.opening, labels.turnover, labels.closing].map((name) => (
                <th key={name} className="group" colSpan={2}>{name}</th>
              ))}
            </tr>
            <tr>
              {PARTS.flatMap((part) => [
                <th key={`${part}-d`} className="num">{labels.debit}</th>,
                <th key={`${part}-c`} className="num">{labels.credit}</th>,
              ])}
            </tr>
          </thead>
          <tbody>
            {data.rows.map((row, i) => <AccountLine key={`${row.code}-${i}`} data={data} tree={tree} row={row} />)}
            <tr className="total">
              <td>{labels.total}</td>
              <Pairs sums={total} />
            </tr>
          </tbody>
        </table>
      </div>
    </>
  );
}
