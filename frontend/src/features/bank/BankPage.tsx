/** The pages of «Банк» (D78): the accounts, an account's statements, a statement. */
import { Report } from "../../shared/ui/Report.tsx";
import type { BankAccounts, BankStatements, OneStatement } from "./api.ts";
import { BankAccountsTable } from "./BankAccounts.tsx";
import { BankStatementsTable, period } from "./BankStatements.tsx";
import { Neighbours, StatementTable } from "./Statement.tsx";

export function BankPage({ company, rest }: { company: string; rest: string[] }) {
  const [key, what] = rest;
  if (!key) {
    return (
      <Report<BankAccounts> company={company} page="bank" current="bank" bar="none"
        title={(d) => d.labels.bank} subtitle={() => ""}>
        {(d) => <BankAccountsTable data={d} />}
      </Report>
    );
  }
  if (what === "statement") {
    return (
      <Report<OneStatement> company={company} page={`bank/${key}/statement`} current="bank" bar="none"
        title={(d) => d.account.title} subtitle={(d) => `${d.labels.statement} · ${period(d.statement)}`}
        action={(d) => <Neighbours data={d} />}>
        {(d) => <StatementTable data={d} />}
      </Report>
    );
  }
  return (
    <Report<BankStatements> company={company} page={`bank/${key}`} current="bank" bar="dates"
      title={(d) => d.account.title} subtitle={(d) => [d.account.currency, d.account.code].filter(Boolean).join(" · ")}>
      {(d) => <BankStatementsTable data={d} />}
    </Report>
  );
}
