/** The pages of a company in React (D258): the server answers their figures at `/api`. */
import { StrictMode } from "react";
import { createRoot } from "react-dom/client";
import { AccountCardTable, WholeAccount } from "../features/card/AccountCard.tsx";
import { companyPath, pageOf } from "../shared/lib/address.ts";
import { DocumentEntry, type EntryData } from "../features/document/Entry.tsx";
import type { AccountCard } from "../features/card/api.ts";
import type { Document } from "../features/document/api.ts";
import type { Journal } from "../features/journal/api.ts";
import type { TrialBalance } from "../features/osv/api.ts";
import { BankPage } from "../features/bank/BankPage.tsx";
import { DocumentMenu } from "../features/document/DocumentMenu.tsx";
import { DocumentTable } from "../features/document/DocumentView.tsx";
import { JournalTable, Search } from "../features/journal/Journal.tsx";
import { Report } from "../shared/ui/Report.tsx";
import { TrialBalanceTable } from "../features/osv/TrialBalance.tsx";

function Page({ company, page, rest }: { company: string; page: string; rest: string[] }) {
  switch (page) {
    case "card": {
      const account = new URLSearchParams(location.search).get("account") ?? "";
      return (
        <Report<AccountCard> company={company} page="card" current="osv" bar="period"
          title={(d) => [`${d.labels.card} ${account}`, ...(d.card.subconto_names ?? [])].join(" · ")}
          barExtra={(d, tools) => <WholeAccount data={d} tools={tools} />}>
          {(d) => <AccountCardTable data={d} />}
        </Report>
      );
    }
    case "journal":
      return (
        <Report<Journal> company={company} page="journal" current="journal" bar="dates"
          title={(d) => d.labels.journal} barExtra={(d, tools) => <Search data={d} tools={tools} />}
          action={(d) => d.writable && (
            <a className="primary" href={companyPath(company, "doc/new")}>{d.labels.addDocument}</a>
          )}>
          {(d) => <JournalTable data={d} />}
        </Report>
      );
    case "bank":
      return <BankPage company={company} rest={rest} />;
    case "doc":
      if (rest[0] === "new") {
        return (
          <Report<EntryData> company={company} page="doc/new" current="journal" bar="none"
            title={(d) => d.labels.newDocument} subtitle={() => ""}>
            {(d) => <DocumentEntry data={d} />}
          </Report>
        );
      }
      return (
        <Report<Document> company={company} page={`doc/${rest[0]}`} current="journal" bar="none"
          title={(d) => `${d.labels.document} №${d.document.number}`}
          subtitle={(d) => [d.document.status === "draft" ? d.labels.draft : "", d.document.date, d.document.memo].filter(Boolean).join(" · ")}
          action={(d) => <DocumentMenu data={d} />}>
          {(d) => (d.form ? <DocumentEntry data={{ ...d, form: d.form }} /> : <DocumentTable data={d} />)}
        </Report>
      );
    default:
      return (
        <Report<TrialBalance> company={company} page="osv" current="osv" bar="period"
          title={(d) => d.labels.osv}>
          {(d) => <TrialBalanceTable data={d} />}
        </Report>
      );
  }
}

const address = pageOf(location.pathname);
createRoot(document.getElementById("root")!).render(
  <StrictMode>{address && <Page {...address} />}</StrictMode>,
);
