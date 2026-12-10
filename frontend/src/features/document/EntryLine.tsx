/** A row of the entry form: Дт and Кт with the subconto their accounts bring, the quantity
 * and the currency cells where its accounts have them (`lineCells`), the sum, the memo —
 * and, under it, why the rules would not post it (the cell is marked). A currency line's
 * manat amount and rate, not typed, show in grey what the server counted. */
import type { KeyboardEvent } from "react";
import { flushSync } from "react-dom";
import type { Labels } from "../../shared/api/answer.ts";
import { Picker, type Choice } from "../../shared/ui/Picker.tsx";
import { choices, newValue } from "./api.ts";
import { ownerOf, withAccount, type AccountChoice, type Line, type Mark, type Side, type ValueChoice } from "./entryModel.ts";
import { InvoiceCell } from "./InvoiceCell.tsx";
import { counts, currencyAfter, currencyCells, namesInvoice, type Counted } from "./lineCells.ts";

type Props = {
  company: string;
  labels: Labels;
  line: Line;
  row: number;
  single: boolean; // the only row: it is not removed
  mark: Mark | null; // this row's, when shown
  columns: { quantity: boolean; currency: boolean; invoice: boolean }; // a cell or a gap
  date: string; // the document's: the e-qaimə still to pay on it
  width: number; // the cells of a row after its number: the words under it span them
  counted: Counted; // what the server counted for this row of a currency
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
        detail={(a) => a.group ?? ""}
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
      <Picker<ValueChoice>
        key={position.pos}
        value={s.subconto[position.pos]}
        shown={label}
        label={position.name}
        placeholder={position.name}
        nothing={labels.noMatches}
        bad={bad(`${which}_sc${position.pos + 1}`)}
        load={(q, signal) => choices<ValueChoice>(company, {
          what: "value", kind: String(position.kind), owner: String(ownerOf(s, position) ?? ""), q,
          account: String(s.account?.id ?? ""), pos: String(position.pos + 1), // its recent first
        }, signal)}
        onPick={(v) => {
          const values = s.subconto.map((was, pos) => (pos === position.pos ? v : was));
          const chosen = { ...s, subconto: values } satisfies Side;
          flushSync(() => change({ [which]: chosen, currency: currencyAfter(line, chosen) }, null));
          if (v) props.picked(which, chosen);
        }}
        onDone={next}
        create={{
          offer: (name) => labels.addValue.replace("{name}", name).replace("{kind}", position.name),
          make: (name) => newValue<ValueChoice>(company, position.kind, name, ownerOf(s, position)),
        }}
      />
    ));
    return [<td key={which}>{account}</td>, <td key={`${which}-sc`} className="sc">{subconto}</td>];
  };

  /** A cell of a number typed: the sum, the amount in the currency, the rate, how many. */
  const number = (cell: "amount" | "currency_amount" | "rate" | "quantity", name: string, grey = "") => (
    <td key={cell} className={bad(cell) ? "num bad" : "num"}>
      <input data-field className="num" inputMode="decimal" aria-label={name} value={line[cell]}
        placeholder={grey} aria-invalid={bad(cell) || undefined} onFocus={(e) => e.target.select()}
        onKeyDown={props.enter} onChange={(e) => change({ [cell]: e.target.value }, `${cell}:${row}`)} />
    </td>
  );
  const gap = (key: string) => <td key={key} className="gap" />;
  const currency = currencyCells(line);
  const currencyPart = !props.columns.currency ? [] : [
    currency === "none" ? gap("currency") : (
      <td key="currency" className="cur">
        <Picker<Choice>
          value={line.currency}
          shown={label}
          label={labels.currency}
          placeholder=""
          nothing={labels.noMatches}
          bad={bad("currency")}
          load={(q, signal) => choices<Choice>(company, { what: "currency", q }, signal)}
          onPick={(c) => flushSync(() => change({ currency: c }, null))}
          onDone={next}
        />
      </td>
    ),
    currency === "all" ? number("currency_amount", labels.inCurrency) : gap("currency_amount"),
    currency === "all" ? number("rate", labels.rate, props.counted?.rate ?? "") : gap("rate"),
  ];

  return (
    <>
      <tr data-row={row}>
        <td className="n">{row + 1}</td>
        {side("debit")}
        {side("credit")}
        {props.columns.quantity && (counts(line) ? number("quantity", labels.quantity) : gap("quantity"))}
        {currencyPart}
        {number("amount", labels.sum, props.counted?.amount ?? "")}
        <td>
          <input data-field aria-label={labels.memo} value={line.memo} onFocus={(e) => e.target.select()}
            onKeyDown={props.enter} onChange={(e) => change({ memo: e.target.value }, `memo:${row}`)} />
        </td>
        {props.columns.invoice && (namesInvoice(line) ? (
          <td className={bad("invoice") ? "inv bad" : "inv"}>
            <InvoiceCell company={company} labels={labels} line={line} date={props.date}
              grey={props.counted?.invoice ?? ""} bad={bad("invoice")} done={next}
              change={(invoice, owed) => change(line.amount.trim() || !owed ? { invoice } : { invoice, amount: owed }, null)} />
          </td>
        ) : gap("invoice"))}
        <td className="n">
          <button type="button" className="remove" tabIndex={-1} title={labels.removeLine}
            aria-label={labels.removeLine} disabled={props.single} onClick={props.remove}>×</button>
        </td>
      </tr>
      {mark && (
        <tr className="why">
          <td />
          <td colSpan={props.width} role="alert">{mark.message}</td>
        </tr>
      )}
    </>
  );
}
