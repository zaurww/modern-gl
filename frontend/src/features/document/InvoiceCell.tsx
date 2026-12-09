/** The e-qaimə of a line: the counterparty's e-qaimə still to pay on the document's day
 * (a payment chooses which it pays — an empty sum takes what is still to pay), or any number typed — the server writes it as the
 * portal does. Left blank, the line shows in grey the number its companions name. */
import { useMemo } from "react";
import { flushSync } from "react-dom";
import type { Labels } from "../../shared/api/answer.ts";
import { amount } from "../../shared/lib/amount.ts";
import { Picker } from "../../shared/ui/Picker.tsx";
import { choices, type InvoiceChoice } from "./api.ts";
import type { Line } from "./entryModel.ts";
import { invoiceSide } from "./lineCells.ts";

type Props = {
  company: string;
  labels: Labels;
  line: Line;
  date: string;
  grey: string; // the companions' number
  bad: boolean;
  change: (invoice: string, owed: string) => void; // owed: what is still to pay on it
  done: (back: boolean) => void;
};

const shown = (item: InvoiceChoice) => item.label;
const detail = (item: InvoiceChoice) => (item.owed ? `${item.date} · ${amount(item.owed)}` : "");

export function InvoiceCell({ company, labels, line, date, grey, bad, change, done }: Props) {
  const value = useMemo(() => (line.invoice ? { id: -1, label: line.invoice } : null), [line.invoice]);
  const side = invoiceSide(line);
  const query = {
    what: "invoice",
    side,
    account: String(line[side].account?.id ?? ""),
    subconto: JSON.stringify(line[side].subconto.map((v) => v?.id ?? null)),
    date,
  };
  return (
    <Picker<InvoiceChoice>
      value={value}
      shown={shown}
      detail={detail}
      label={labels.invoice}
      placeholder={grey}
      nothing={labels.noMatches}
      bad={bad}
      load={(q, signal) => choices<InvoiceChoice>(company, { ...query, q }, signal)}
      onPick={(item) => flushSync(() => change(item?.label ?? "", item?.owed ?? ""))}
      onDone={done}
      create={{
        offer: (text) => labels.invoiceNumber.replace("{name}", text),
        make: async (text) => ({ id: -2, label: text }),
      }}
    />
  );
}
