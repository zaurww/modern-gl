/** Operations from outside looked through before «Провести» (D290): not line by line but by
 * counterparty — its money one way is one row and one decision, the kind and the account.
 * The few the program is not sure of come first, each with why and «Всё верно»; the rest
 * below; a row opens to its operations. A tick marks rows for one action on all of them:
 * kind, account, leave out (Del), all right. A row never moves while it is worked on. */
import { Fragment, useRef, useState } from "react";
import type { Answer } from "../../shared/api/answer.ts";
import { Tick, TickAll, tickKeys, useTicks } from "../../shared/ui/Tick.tsx";
import type { LineAccount } from "./api.ts";
import type { Party, ReviewGroup, Reviewed } from "./reviewApi.ts";
import { ReviewMarked } from "./ReviewMarked.tsx";
import { arranged, waits, withAccount, withConfirmed, withKind, withLeft, type Decisions, type Show } from "./reviewModel.ts";
import { GroupRow, OperationRow } from "./ReviewRows.tsx";

const WIDTH = 7; // the columns of the table

/** The counterparties of the groups: those the source names (a fee, a tax name nobody). */
const parties = (groups: ReviewGroup[]): Party[] =>
  groups.filter((g) => g.tin || g.fullName).map((g) => ({ tin: g.tin, name: g.fullName }));

export type ReviewProps = {
  seen: Reviewed;
  labels: Answer["labels"];
  decisions: Decisions;
  decide: (next: Decisions) => void;
  loadAccounts: (q: string, signal: AbortSignal) => Promise<LineAccount[]>;
  onNewKind: (key: string, nature: string) => void;
  /** The marked counterparties put into a folder of the directory (D297). */
  onFolder?: (parties: Party[], group: number | string) => void;
  disabled: boolean;
};

export function Review(props: ReviewProps) {
  const { seen, labels, decisions: d, decide, disabled } = props;
  const groups = seen.groups ?? [];
  const first = useRef(groups.map((g) => ({ key: g.key, doubt: g.doubt }))).current;
  const [show, setShow] = useState<Show>("all");
  const [open, setOpen] = useState<ReadonlySet<string>>(new Set());
  const { doubts, rest } = arranged(groups, first, show);
  const ticks = useTicks([...doubts, ...rest].map((g) => g.key));
  const rows = new Map(seen.rows.map((r) => [r.reference, r]));
  const operations = (keys: string[]) => groups.filter((g) => keys.includes(g.key)).flatMap((g) => g.operations);
  const leave = (keys: string[], out: boolean) => decide(withLeft(d, operations(keys), out));
  const fold = (key: string, on: boolean) => {
    const next = new Set(open);
    if (on) next.add(key);
    else next.delete(key);
    setOpen(next);
  };
  const filters: [Show, string, number][] = [
    ["all", labels.reviewAll, groups.length],
    ["doubts", labels.reviewDoubts, groups.filter((g) => waits(g, d)).length],
    ["without", labels.reviewWithout, groups.filter((g) => g.without > 0).length],
  ];
  const line = (g: ReviewGroup) => (
    <Fragment key={g.key}>
      <GroupRow {...props} group={g} open={open.has(g.key)} onOpen={(on) => fold(g.key, on)}
        onLeave={(out) => leave([g.key], out)} tick={<Tick ticks={ticks} id={g.key} label={g.name} />} />
      {open.has(g.key) && g.operations.map((r) => rows.get(r)).map((r) => r && (
        <OperationRow key={r.reference} row={r} labels={labels} disabled={disabled} left={d.left.has(r.reference)}
          onLeave={(out) => decide(withLeft(d, [r.reference], out))} />
      ))}
    </Fragment>
  );
  const part = (title: string, mine: ReviewGroup[], hint = "") => mine.length > 0 && (
    <>
      <tr className="group"><td colSpan={WIDTH}>{title}{hint && <span className="hint"> · {hint}</span>}</td></tr>
      {mine.map(line)}
    </>
  );
  return (
    <div onKeyDown={tickKeys(ticks, () => leave(ticks.keys, true))}>
      <div className="bar">
        <div className="segments" role="group">
          {filters.map(([value, label, n]) => (value === "all" || n > 0 || value === show) && (
            <button key={value} type="button" aria-pressed={show === value} onClick={() => setShow(value)}>
              {label.replace("{n}", String(n))}
            </button>
          ))}
        </div>
        {ticks.count > 0 && seen.kinds && (
          <>
            <ReviewMarked labels={labels} groups={groups.filter((g) => ticks.has(g.key))} kinds={seen.kinds}
              loadAccounts={props.loadAccounts}
              onKind={(kind) => decide(withKind(d, groups, ticks.keys, kind))}
              onAccount={(account) => decide(withAccount(d, ticks.keys, account))}
              folders={seen.folders ?? []}
              onFolder={props.onFolder && ((group) => props.onFolder?.(parties(groups.filter((g) => ticks.has(g.key))), group))}
              onConfirm={() => decide(withConfirmed(d, ticks.keys))}
              onLeave={(out) => leave(ticks.keys, out)} />
            <button type="button" className="add" onClick={ticks.clear}>{labels.unmark}</button>
          </>
        )}
      </div>
      <div className="wrap">
        <table className="full list rows review">
          <thead>
            <tr>
              <th className="tick"><TickAll ticks={ticks} label={labels.tickAll} /></th>
              <th>{labels.counterparty}</th><th className="num">{labels.operationsCount}</th>
              <th className="num">{labels.moneyIn}</th><th className="num">{labels.moneyOut}</th>
              <th>{labels.kind}</th><th>{labels.account}</th>
            </tr>
          </thead>
          <tbody>
            {part(labels.toCheck, doubts, labels.toCheckHint)}
            {doubts.length > 0 ? part(labels.theRest, rest) : rest.map(line)}
          </tbody>
        </table>
      </div>
    </div>
  );
}
