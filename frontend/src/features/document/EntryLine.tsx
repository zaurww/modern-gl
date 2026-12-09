/** A row of the entry form: Дт and Кт with the subconto their accounts bring, the sum, the
 * memo — and, under it, why the rules would not post it (the cell is marked). */
import type { KeyboardEvent } from "react";
import { flushSync } from "react-dom";
import type { Labels } from "../../shared/api/answer.ts";
import { Picker, type Choice } from "../../shared/ui/Picker.tsx";
import { choices } from "./api.ts";
import { ownerOf, withAccount, type AccountChoice, type Line, type Mark, type Side } from "./entryModel.ts";

type Props = {
  company: string;
  labels: Labels;
  line: Line;
  row: number;
  single: boolean; // the only row: it is not removed
  mark: Mark | null; // this row's, when shown
  change: (line: Partial<Line>, group: string | null) => void; // group: the cell typed in (Ctrl+Z)
  remove: () => void;
  done: (back: boolean) => void; // on to the next cell
  picked: (which: "debit" | "credit", side: Side) => void; // an element chosen: «as the last time»
  enter: (e: KeyboardEvent<HTMLElement>) => void;
};

const label = (item: Choice) => item.label;

export function EntryLine(props: Props) {
  const { company, labels, line, row, mark, change, done } = props;
  const bad = (cell: string) => mark?.cell === cell;
  const next = (back: boolean) => done(back);

  const side = (which: "debit" | "credit") => {
    const s = line[which];
    const account = (
      <Picker<AccountChoice>
        value={s.account}
        shown={label}
        label={which === "debit" ? labels.debitFull : labels.creditFull}
        placeholder=""
        nothing={labels.noMatches}
        bad={bad(which)}
        load={(q, signal) => choices<AccountChoice>(company, { what: "account", q }, signal)}
        onPick={(a) => flushSync(() => change({ [which]: withAccount(a) }, null))}
        onDone={next}
      />
    );
    const subconto = (s.account?.subconto ?? []).map((position) => (
      <Picker<Choice>
        key={position.pos}
        value={s.subconto[position.pos]}
        shown={label}
        label={position.name}
        placeholder={position.name}
        nothing={labels.noMatches}
        bad={bad(`${which}_sc${position.pos + 1}`)}
        load={(q, signal) => choices<Choice>(company, {
          what: "value", kind: String(position.kind), owner: String(ownerOf(s, position) ?? ""), q,
          account: String(s.account?.id ?? ""), pos: String(position.pos + 1), // its recent first
        }, signal)}
        onPick={(v) => {
          const values = s.subconto.map((was, pos) => (pos === position.pos ? v : was));
          const chosen = { ...s, subconto: values } satisfies Side;
          flushSync(() => change({ [which]: chosen }, null));
          if (v) props.picked(which, chosen);
        }}
        onDone={next}
      />
    ));
    return [<td key={which}>{account}</td>, <td key={`${which}-sc`} className="sc">{subconto}</td>];
  };

  return (
    <>
      <tr data-row={row}>
        <td className="n">{row + 1}</td>
        {side("debit")}
        {side("credit")}
        <td className={bad("amount") ? "num bad" : "num"}>
          <input data-field className="num" inputMode="decimal" aria-label={labels.sum} value={line.amount}
            aria-invalid={bad("amount") || undefined} onFocus={(e) => e.target.select()}
            onKeyDown={props.enter} onChange={(e) => change({ amount: e.target.value }, `amount:${row}`)} />
        </td>
        <td>
          <input data-field aria-label={labels.memo} value={line.memo} onFocus={(e) => e.target.select()}
            onKeyDown={props.enter} onChange={(e) => change({ memo: e.target.value }, `memo:${row}`)} />
        </td>
        <td className="n">
          <button type="button" className="remove" tabIndex={-1} title={labels.removeLine}
            aria-label={labels.removeLine} disabled={props.single} onClick={props.remove}>×</button>
        </td>
      </tr>
      {mark && (
        <tr className="why">
          <td />
          <td colSpan={7} role="alert">{mark.message}</td>
        </tr>
      )}
    </>
  );
}
