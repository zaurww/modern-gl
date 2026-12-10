/** «Банк и касса»: the bank accounts by group — the last statement, how far it agrees
 * with the bank, the balance (D78). A row opens the account's statements. */
import { amount } from "../../shared/lib/amount.ts";
import { companyPath } from "../../shared/lib/address.ts";
import { day } from "../../shared/lib/day.ts";
import { useState } from "react";
import type { BankAccounts } from "./api.ts";
import { NewAccountCard } from "./NewAccount.tsx";

/** The accounts and, with `--write`, «Новый счёт»: open at once when there is no account. */
export function BankAccountsPage({ data }: { data: BankAccounts }) {
  const [adding, setAdding] = useState(false);
  const form = data.newAccount;
  if (form && (adding || !data.groups.length)) {
    return <NewAccountCard data={data} form={form} onCancel={data.groups.length ? () => setAdding(false) : undefined} />;
  }
  return (
    <>
      {form && (
        <div className="bar">
          <button type="button" className="plain" onClick={() => setAdding(true)}>+ {data.labels.newAccount}</button>
        </div>
      )}
      <BankAccountsTable data={data} />
    </>
  );
}

export function BankAccountsTable({ data }: { data: BankAccounts }) {
  const { labels, company } = data;
  if (!data.groups.length) return <p className="empty">{labels.nothing}</p>;
  return (
    <div className="wrap">
      <table className="full list">
        <thead>
          <tr>
            <th>{labels.account}</th>
            <th>{labels.lastStatement}</th><th>{labels.withBank}</th>
            <th className="num">{labels.remainder}</th>
          </tr>
        </thead>
        <tbody>
          {data.groups.map((group) => [
            <tr key={group.kind} className="group"><td colSpan={4}>{group.name}</td></tr>,
            ...group.accounts.map((a) => (
              <tr key={a.key} className={a.closed ? "done" : ""}>
                <td className="grow">
                  <a className="link" href={companyPath(company, `bank/${a.key}`)}>{a.title}</a>
                  {a.currency && <span className="where"> · {a.currency}</span>}
                </td>
                <td className={a.last ? "" : "where"}>{a.last ? day(a.last) : labels.noStatements}</td>
                <td className={a.tone ? `tone ${a.tone}` : ""}>{a.checks}</td>
                <td className="num">{amount(a.balance)}</td>
              </tr>
            )),
          ])}
        </tbody>
      </table>
    </div>
  );
}
