/** The pages of «Банк» (D78): the accounts, an account's statements, a statement. */
import { More } from "../../shared/ui/More.tsx";
import { Report } from "../../shared/ui/Report.tsx";
import type { Answer } from "../../shared/api/answer.ts";
import { companyPath } from "../../shared/lib/address.ts";
import type { BankAccounts, BankStatements, OneStatement } from "./api.ts";
import type { PortalPage } from "./portalApi.ts";
import type { BankSettingsPage } from "./settingsApi.ts";
import { BankRates } from "./BankRates.tsx";
import { BankSettings } from "./BankSettings.tsx";
import type { RatesPage } from "./settingsApi.ts";
import { StatementMenu } from "./Advances.tsx";
import { AccountDetailsCard } from "./AccountDetails.tsx";
import { BankAccountsPage } from "./BankAccounts.tsx";
import { BankFile } from "./BankFile.tsx";
import { BankPortal } from "./BankPortal.tsx";
import { AccountMenu } from "./RemoveLoaded.tsx";
import { BankStatementsTable, period } from "./BankStatements.tsx";
import { Neighbours, StatementTable } from "./Statement.tsx";
import { StatementLine } from "./StatementLine.tsx";
import { OpeningOffer } from "./OpeningOffer.tsx";
import { useState } from "react";

/** Today as the user's clock says it: the day of a cash operation typed now. */
const today = () => new Date().toLocaleDateString("sv");

export function BankPage({ company, rest }: { company: string; rest: string[] }) {
  const [key, what] = rest;
  /** The line typed by hand (D270): a bank's statement comes by a file, so its line waits
   * behind «⋯ → Добавить строку вручную»; a cash desk is typed — its line is there at once. */
  const [typing, setTyping] = useState(false);
  const [adding, setAdding] = useState(false); // «⋯ → Новый счёт» of the accounts
  const [detailing, setDetailing] = useState(false); // «⋯ → Реквизиты счёта…» of an account
  /** «Загрузить выписку…» — the one blue button of the bank's pages, when writing. */
  const load = (d: Answer, account?: string) => d.writable && (
    <a className="primary" href={companyPath(company, "bank/file", account ? { account } : undefined)}>
      {d.labels.loadFile}
    </a>
  );
  /** «Операция кассы» — a cash desk's blue button: today's statement, its line open. */
  const cashLine = (d: Answer, account: string) => d.writable && (
    <a className="primary" href={companyPath(company, `bank/${account}/statement`, { from: today(), to: today() })}>
      {d.labels.cashLine}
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
      <Report<Answer> company={company} page="bank/file" current="bank" bar="none" narrow
        title={(d) => d.labels.fromFile} subtitle={() => ""}>
        {(d) => <BankFile data={d} />}
      </Report>
    );
  }
  if (key === "rates") {
    return (
      <Report<RatesPage> company={company} page="bank/rates" current="bank" bar="dates"
        title={(d) => d.labels.ratesTitle} subtitle={() => ""}>
        {(d, reload) => <BankRates data={d} reload={reload} />}
      </Report>
    );
  }
  if (key === "settings") {
    return (
      <Report<BankSettingsPage> company={company} page="bank/settings" current="bank" bar="none"
        title={(d) => d.labels.settingsTitle} subtitle={() => ""}>
        {(d) => <BankSettings data={d} />}
      </Report>
    );
  }
  if (what === "portal") {
    return (
      <Report<PortalPage> company={company} page={`bank/${key}/portal`} current="bank" bar="none" narrow
        title={(d) => d.labels.fromPortal} subtitle={(d) => d.account.title}>
        {(d) => <BankPortal data={d} />}
      </Report>
    );
  }
  if (!key) {
    return (
      <Report<BankAccounts> company={company} page="bank" current="bank" bar="none" narrow
        title={(d) => d.labels.bank} subtitle={() => ""}
        action={(d) => (
          <>
            {d.newAccount && d.groups.length > 0 && !adding && (
              <More label={d.labels.more} items={[
                { label: d.labels.newAccount, run: () => setAdding(true) },
                { label: d.labels.ratesMenu, run: () => location.assign(companyPath(company, "bank/rates")) },
                { label: d.labels.bankSettings, run: () => location.assign(companyPath(company, "bank/settings")) },
              ]} />
            )}
            {load(d)}
          </>
        )}>
        {(d) => <BankAccountsPage data={d} adding={adding} onCancel={() => setAdding(false)} />}
      </Report>
    );
  }
  if (what === "statement") {
    return (
      <Report<OneStatement> company={company} page={`bank/${key}/statement`} current="bank" bar="none"
        title={(d) => d.account.title} subtitle={(d) => `${d.labels.statement} · ${period(d.statement)}`}
        action={(d) => (
          <>
            <StatementMenu data={d} onHandLine={d.account.cash ? undefined : () => setTyping(true)} />
            <Neighbours data={d} />
          </>
        )}>
        {(d, reload) => (
          <>
            {d.opening && <OpeningOffer company={company} account={d.account.key} offer={d.opening} reload={reload} />}
            <StatementTable data={d} reload={reload} />
            {d.entry && (d.account.cash || typing) && <StatementLine data={d} reload={reload} />}
          </>
        )}
      </Report>
    );
  }
  return (
    <Report<BankStatements> company={company} page={`bank/${key}`} current="bank" bar="dates" narrow
      title={(d) => d.account.title} subtitle={(d) => d.account.currency}
      action={(d) => (
        <>
          <AccountMenu data={d} onDetails={() => setDetailing(true)} />
          {d.account.deposit ? fromPortal(d, d.account.key) : d.account.cash ? cashLine(d, d.account.key) : load(d, d.account.key)}
        </>
      )}>
      {(d, reload) => (
        <>
          {d.opening && <OpeningOffer company={company} account={d.account.key} offer={d.opening} reload={reload} />}
          {detailing && d.details && <AccountDetailsCard data={d} details={d.details} onCancel={() => setDetailing(false)} />}
          <BankStatementsTable data={d} />
        </>
      )}
    </Report>
  );
}
