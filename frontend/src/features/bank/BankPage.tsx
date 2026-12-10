/** The pages of «Банк» (D78): the accounts, an account's statements, a statement. */
import { Report } from "../../shared/ui/Report.tsx";
import type { Answer } from "../../shared/api/answer.ts";
import { companyPath } from "../../shared/lib/address.ts";
import type { BankAccounts, BankStatements, OneStatement, PortalPage } from "./api.ts";
import { StatementMenu } from "./Advances.tsx";
import { BankAccountsPage } from "./BankAccounts.tsx";
import { BankFile } from "./BankFile.tsx";
import { BankPortal } from "./BankPortal.tsx";
import { AccountMenu } from "./RemoveLoaded.tsx";
import { BankStatementsTable, period } from "./BankStatements.tsx";
import { Neighbours, StatementTable } from "./Statement.tsx";
import { StatementLine } from "./StatementLine.tsx";
import { OpeningOffer } from "./OpeningOffer.tsx";
import { useState } from "react";

/** The line typed by hand (D270) behind «+ Добавить строку»: an empty row of fields under
 * the statement told a newcomer nothing (2026-12-10). */
function TypedLine({ data, reload }: { data: OneStatement; reload: () => void }) {
  const [open, setOpen] = useState(false);
  if (!open) {
    return (
      <div className="bar">
        <button type="button" className="add" onClick={() => setOpen(true)}>{data.labels.addHandLine}</button>
      </div>
    );
  }
  return <StatementLine data={data} reload={reload} />;
}

export function BankPage({ company, rest }: { company: string; rest: string[] }) {
  const [key, what] = rest;
  /** «Загрузить выписку…» — the one blue button of the bank's pages, when writing. */
  const load = (d: Answer, account?: string) => d.writable && (
    <a className="primary" href={companyPath(company, "bank/file", account ? { account } : undefined)}>
      {d.labels.loadFile}
    </a>
  );
  /** «Загрузить с портала» — the ƏDV deposit account's blue button (D272). */
  const fromPortal = (d: Answer, account: string) => d.writable && (
    <a className="primary" href={companyPath(company, `bank/${account}/portal`, { from: d.period.from, to: d.period.to })}>
      {d.labels.loadPortal}
    </a>
  );
  if (key === "file") {
    return (
      <Report<Answer> company={company} page="bank/file" current="bank" bar="none"
        title={(d) => d.labels.fromFile} subtitle={() => ""}>
        {(d) => <BankFile data={d} />}
      </Report>
    );
  }
  if (what === "portal") {
    return (
      <Report<PortalPage> company={company} page={`bank/${key}/portal`} current="bank" bar="none"
        title={(d) => d.labels.fromPortal} subtitle={(d) => d.account.title}>
        {(d) => <BankPortal data={d} />}
      </Report>
    );
  }
  if (!key) {
    return (
      <Report<BankAccounts> company={company} page="bank" current="bank" bar="none"
        title={(d) => d.labels.bank} subtitle={() => ""} action={(d) => load(d)}>
        {(d) => <BankAccountsPage data={d} />}
      </Report>
    );
  }
  if (what === "statement") {
    return (
      <Report<OneStatement> company={company} page={`bank/${key}/statement`} current="bank" bar="none"
        title={(d) => d.account.title} subtitle={(d) => `${d.labels.statement} · ${period(d.statement)}`}
        action={(d) => <><StatementMenu data={d} /><Neighbours data={d} /></>}>
        {(d, reload) => (
          <>
            {d.opening && <OpeningOffer company={company} account={d.account.key} offer={d.opening} reload={reload} />}
            <StatementTable data={d} reload={reload} />
            {d.entry && <TypedLine data={d} reload={reload} />}
          </>
        )}
      </Report>
    );
  }
  return (
    <Report<BankStatements> company={company} page={`bank/${key}`} current="bank" bar="dates"
      title={(d) => d.account.title} subtitle={(d) => d.account.currency}
      action={(d) => (
        <>
          <AccountMenu data={d} />
          {d.account.deposit ? fromPortal(d, d.account.key) : !d.account.cash && load(d, d.account.key)}
        </>
      )}>
      {(d, reload) => (
        <>
          {d.opening && <OpeningOffer company={company} account={d.account.key} offer={d.opening} reload={reload} />}
          <BankStatementsTable data={d} />
        </>
      )}
    </Report>
  );
}
