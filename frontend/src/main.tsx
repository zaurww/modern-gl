/** The pages of a company in React (D258): the server answers their figures at `/api`. */
import { StrictMode } from "react";
import { createRoot } from "react-dom/client";
import { AccountCardTable, WholeAccount } from "./AccountCard.tsx";
import { pageOf } from "./address.ts";
import type { AccountCard, Document, Journal, TrialBalance } from "./api.ts";
import { DocumentTable } from "./Document.tsx";
import { JournalTable, Search } from "./Journal.tsx";
import { Report } from "./Report.tsx";
import { TrialBalanceTable } from "./TrialBalance.tsx";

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
          title={(d) => d.labels.journal} barExtra={(d, tools) => <Search data={d} tools={tools} />}>
          {(d) => <JournalTable data={d} />}
        </Report>
      );
    case "doc":
      return (
        <Report<Document> company={company} page={`doc/${rest[0]}`} current="journal" bar="none"
          title={(d) => `${d.labels.document} №${d.document.number}`}
          subtitle={(d) => [d.document.date, d.document.memo].filter(Boolean).join(" · ")}>
          {(d) => <DocumentTable data={d} />}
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
