/** The React pages (D-new): the trial balance and the account card; the rest is the server's. */
import { StrictMode } from "react";
import { createRoot } from "react-dom/client";
import { AccountCardTable } from "./AccountCard.tsx";
import { pageOf } from "./address.ts";
import type { AccountCard, TrialBalance } from "./api.ts";
import { Report } from "./Report.tsx";
import { TrialBalanceTable } from "./TrialBalance.tsx";

function Page({ company, page }: { company: string; page: string }) {
  if (page === "card") {
    const account = new URLSearchParams(location.search).get("account") ?? "";
    return (
      <Report<AccountCard> company={company} page="card" keep={{ account }}
        title={(d) => `${d.labels.card} ${account}`}>
        {(d) => <AccountCardTable data={d} />}
      </Report>
    );
  }
  return (
    <Report<TrialBalance> company={company} page="osv" keep={{}} title={(d) => d.labels.osv}>
      {(d) => <TrialBalanceTable data={d} />}
    </Report>
  );
}

const address = pageOf(location.pathname);
createRoot(document.getElementById("root")!).render(
  <StrictMode>{address && <Page {...address} />}</StrictMode>,
);
