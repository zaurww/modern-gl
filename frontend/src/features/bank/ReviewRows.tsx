/** The rows of `Review` (D290): a counterparty with its kind and account, and under it, when
 * open, its operations — each can be left out. */
import type { ReactNode } from "react";
import type { Answer } from "../../shared/api/answer.ts";
import { amount } from "../../shared/lib/amount.ts";
import { day } from "../../shared/lib/day.ts";
import { Toggle } from "../../shared/ui/Toggle.tsx";
import type { FileRow } from "./api.ts";
import { AccountChoice, KindSelect } from "./Choice.tsx";
import type { ReviewGroup } from "./reviewApi.ts";
import type { ReviewProps } from "./Review.tsx";
import { waits, withAccount, withConfirmed, withKind } from "./reviewModel.ts";

type GroupRowProps = ReviewProps & {
  group: ReviewGroup; open: boolean; onOpen: (on: boolean) => void; onLeave: (out: boolean) => void; tick: ReactNode;
};

export function GroupRow({ group: g, open, onOpen, onLeave, tick, ...props }: GroupRowProps) {
  const { seen, labels, decisions: d, decide, disabled } = props;
  const left = g.operations.filter((r) => d.left.has(r)).length;
  const none = left === g.operations.length;
  const kind = d.kinds[g.key] ?? g.kind ?? "";
  return (
    <tr className={none ? "done" : ""}>
      <td className="tick">{tick}</td>
      <td className="grow" title={g.fullName}>
        <span className="opens">
          <Toggle open={open} labels={labels} onToggle={onOpen} />
          <span>
            {g.name}
            {(g.tin || g.folder) && <span className="under">{[g.tin, g.folder].filter(Boolean).join(" · ")}</span>}
            {waits(g, d) && (
              <span className="under tone amber">
                {g.doubt}{" "}
                <button type="button" className="add" onClick={() => decide(withConfirmed(d, [g.key]))}>{labels.allRight}</button>
              </span>
            )}
            {left > 0 && (
              <span className="under">
                {none ? labels.notLoaded : labels.leftSome.replace("{n}", String(left))}{" "}
                <button type="button" className="add" onClick={() => onLeave(false)}>{labels.takeBack}</button>
              </span>
            )}
          </span>
        </span>
      </td>
      <td className="num">
        {g.operations.length}
        {g.without > 0 && <span className="under">{labels.withoutInvoice.replace("{n}", String(g.without))}</span>}
      </td>
      <td className="num">{amount(g.in)}</td>
      <td className="num">{amount(g.out)}</td>
      {g.fixed ? <td /> : <td>
        <KindSelect labels={labels} value={kind} kinds={seen.kinds?.[g.direction] ?? []} disabled={disabled || none}
          onPick={(k) => decide(withKind(d, seen.groups ?? [], [g.key], k))}
          onNew={g.nature ? () => props.onNewKind(g.key, g.nature ?? "") : undefined} />
      </td>}
      <td className="where">
        {g.fixed ? g.account : (
          <AccountChoice labels={labels} account={g.account} disabled={disabled || none} load={props.loadAccounts}
            onPick={(account) => decide(withAccount(d, [g.key], account))} />
        )}
      </td>
    </tr>
  );
}

export function OperationRow({ row: r, labels, left, disabled, onLeave }: {
  row: FileRow; labels: Answer["labels"]; left: boolean; disabled: boolean; onLeave: (out: boolean) => void;
}) {
  return (
    <tr className={left ? "done operation" : "operation"}>
      <td />
      <td>{day(r.date)}</td>
      <td />
      <td className="num">{amount(r.in)}</td>
      <td className="num">{amount(r.out)}</td>
      <td colSpan={2}>
        {left ? labels.notLoaded : r.tone === "amber" ? <span className="tone amber">{r.state}</span> : r.invoices || labels.noInvoice}
        <span className="acts">
          <button type="button" className="add" disabled={disabled} onClick={() => onLeave(!left)}>
            {left ? labels.takeBack : labels.leaveOut}
          </button>
        </span>
      </td>
    </tr>
  );
}
