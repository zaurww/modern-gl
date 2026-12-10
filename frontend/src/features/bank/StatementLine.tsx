/** The line under a statement (D78, D270): a bank's line typed as it is read —
 * [date] · counterparty · account · [its analytics] · [e-qaimə] · money in · money out ·
 * purpose. Enter goes on through what is left, and posts at the amount (or the purpose);
 * a counterparty brings its account «as last time», and Enter passes it by; an e-qaimə
 * brings what is unpaid of it; Esc — empty again. The server builds the operation by the
 * program's rules (`application.bank.entry_line`). */
import { useEffect, useRef, useState, type KeyboardEvent } from "react";
import { flushSync } from "react-dom";
import { Problem } from "../../shared/api/http.ts";
import { Picker } from "../../shared/ui/Picker.tsx";
import {
  lastTime, lineAccounts, lineInvoices, lineValues, newCounterparty, postLine,
  type LineAccount, type LineInvoice, type LineValue, type OneStatement,
} from "./api.ts";

type Line = {
  date: string;
  counterparty: LineValue | null;
  account: LineAccount | null;
  auto: boolean; // the account came «as last time»: Enter passes it by
  analytics: LineValue | null;
  invoice: LineInvoice | null;
  in: string;
  out: string;
  memo: string;
};

const empty = (date: string): Line => ({
  date, counterparty: null, account: null, auto: false, analytics: null, invoice: null, in: "", out: "", memo: "",
});
const label = (item: { label: string }) => item.label;

export function StatementLine({ data, reload }: { data: OneStatement; reload: () => void }) {
  const { labels, company } = data;
  const key = data.account.key;
  const { from, to } = data.statement;
  const kind = data.entry?.counterpartyKind ?? null;
  const [line, setLine] = useState<Line>(() => empty(from));
  const [error, setError] = useState("");
  const [busy, setBusy] = useState(false);
  const row = useRef<HTMLTableRowElement>(null);
  // «as last time» being asked: Enter on the counterparty waits for it, to pass the account
  const asked = useRef<Promise<boolean>>(Promise.resolve(false));
  const change = (next: Partial<Line>) => flushSync(() => setLine((was) => ({ ...was, ...next })));
  /** The cells in the order typed: the money column of the account's way first. */
  const fields = () => {
    const all = [...(row.current?.querySelectorAll<HTMLElement>("[data-field]") ?? [])];
    const at = (which: string) => all.findIndex((f) => f.dataset.money === which);
    const [i, o] = [at("in"), at("out")];
    if (money[0] === "out" && i >= 0 && o >= 0) [all[i], all[o]] = [all[o], all[i]];
    return all;
  };
  const start = () => fields()[0]?.focus();

  useEffect(() => {
    setLine(empty(from));
  }, [from, to]);

  useEffect(() => { // opened: in sight, type at once
    requestAnimationFrame(() => {
      row.current?.scrollIntoView({ block: "nearest" });
      fields()[0]?.focus();
    });
  }, []);

  const money = line.account?.direction === "in" ? ["in", "out"] : ["out", "in"];
  const invoices = Boolean(line.account?.invoice && line.counterparty);

  const save = async () => {
    setBusy(true);
    try {
      await postLine(company, key, {
        date: line.date, from, to,
        counterparty: line.counterparty?.id ?? null,
        account: line.account?.account ?? null,
        bank: line.account?.bank ?? null,
        analytics: line.analytics?.id ?? null,
        invoice: line.invoice?.label ?? "",
        in: line.in, out: line.out, memo: line.memo,
      });
      setError("");
      setLine(empty(line.date));
      reload();
      requestAnimationFrame(start);
    } catch (e) {
      setError(e instanceof Problem ? e.message : String(e));
    }
    setBusy(false);
  };

  /** On to the next cell; past the account «as last time»; at the amount or the purpose —
   * post. */
  const done = (back: boolean, skip = 0) => {
    const all = fields();
    const here = all.indexOf(document.activeElement as HTMLElement);
    const target = all[here + (back ? -1 : 1 + skip)];
    if (back || target) target?.focus();
  };
  const amountKeys = (e: KeyboardEvent<HTMLInputElement>, which: "in" | "out") => {
    if (e.key !== "Enter") return;
    e.preventDefault();
    if (e.shiftKey) return done(true);
    if (line[which].trim()) return void save();
    const other = which === "in" ? "out" : "in";
    if (money[0] === which && !line[other].trim()) return done(false); // the other column
    setError(labels.enterAmount);
  };
  const keys = (e: KeyboardEvent<HTMLTableRowElement>) => {
    if (e.key === "Escape") {
      e.preventDefault();
      setLine(empty(line.date));
      setError("");
      requestAnimationFrame(start);
    }
  };

  const pickCounterparty = (value: LineValue | null) => {
    change({ counterparty: value, invoice: null });
    asked.current = Promise.resolve(line.auto);
    if (!value || (line.account && !line.auto)) return;
    asked.current = lastTime(company, key, value.id).then((last) => {
      if (!last) return false;
      change({ account: last.account, analytics: last.analytics, auto: true });
      return true;
    });
  };
  const pickInvoice = (invoice: LineInvoice | null) => {
    const which = money[0] as "in" | "out";
    change({ invoice, ...(invoice && !line[which].trim() ? { [which]: invoice.amount } : {}) });
  };

  const amount = (which: "in" | "out") => (
    <td key={which}>
      <input data-field data-money={which} className="num" value={line[which]} placeholder={which === "in" ? labels.moneyIn : labels.moneyOut}
        aria-label={which === "in" ? labels.moneyIn : labels.moneyOut}
        onChange={(e) => change({ [which]: e.target.value })} onKeyDown={(e) => amountKeys(e, which)} />
    </td>
  );
  return (
    <div className="bankline">
      <table className="full sheet">
        <tbody>
          <tr ref={row} onKeyDown={keys}>
            {from !== to && (
              <td className="day">
                <input data-field type="date" min={from} max={to} value={line.date} aria-label={labels.date}
                  onChange={(e) => change({ date: e.target.value })}
                  onKeyDown={(e) => e.key === "Enter" && (e.preventDefault(), done(e.shiftKey))} />
              </td>
            )}
            <td>
              {kind !== null && (
                <Picker<LineValue> value={line.counterparty} shown={label} label={labels.counterparty}
                  placeholder={labels.counterparty} nothing={labels.noMatches}
                  load={(q, signal) => lineValues(company, kind, q, signal)} onPick={pickCounterparty}
                  onDone={(back) => (back ? done(true) : void asked.current.then((auto) => done(false, auto ? 1 : 0)))}
                  create={{
                    offer: (name) => labels.addValue.replace("{name}", name).replace("{kind}", data.entry?.counterpartyName ?? ""),
                    make: (name) => newCounterparty(company, kind, name),
                  }} />
              )}
            </td>
            <td>
              <Picker<LineAccount> value={line.account} shown={label} detail={(a) => a.group} label={labels.account}
                placeholder={labels.lineAccount} nothing={labels.noMatches}
                load={(q, signal) => lineAccounts(company, key, q, signal)}
                onPick={(account) => change({ account, auto: false, analytics: null, invoice: null })}
                onDone={done} />
            </td>
            {line.account?.analytics && (
              <td>
                <Picker<LineValue> value={line.analytics} shown={label} label={line.account.analytics.name}
                  placeholder={line.account.analytics.name} nothing={labels.noMatches}
                  load={(q, signal) => lineValues(company, line.account!.analytics!.kind, q, signal)}
                  onPick={(analytics) => change({ analytics })} onDone={done} />
              </td>
            )}
            {invoices && (
              <td className="inv">
                <Picker<LineInvoice> value={line.invoice} shown={label} label={labels.invoice}
                  placeholder={labels.invoice} nothing={labels.noMatches}
                  detail={(i) => `${i.date} · ${i.amount}`}
                  load={(q, signal) => lineInvoices(company, key, {
                    counterparty: String(line.counterparty!.id), account: String(line.account!.account), date: line.date, q,
                  }, signal)}
                  onPick={pickInvoice} onDone={done} />
              </td>
            )}
            {amount("in")}
            {amount("out")}
            <td className="memo">
              <input data-field value={line.memo} placeholder={labels.purpose} aria-label={labels.purpose}
                onChange={(e) => change({ memo: e.target.value })}
                onKeyDown={(e) => {
                  if (e.key !== "Enter") return;
                  e.preventDefault();
                  if (e.shiftKey) done(true);
                  else void save();
                }} />
            </td>
          </tr>
        </tbody>
      </table>
      <p className={error ? "note tone red" : "note"} role={error ? "alert" : undefined}>
        {busy ? "" : error || labels.lineHint}
      </p>
    </div>
  );
}
