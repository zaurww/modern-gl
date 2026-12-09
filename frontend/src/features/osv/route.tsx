/** «Оборотно-сальдовая ведомость» (D190) — the server's section `web/osv`. */
import type { Route } from "../../shared/ui/route.ts";
import { Report } from "../../shared/ui/Report.tsx";
import type { TrialBalance } from "./api.ts";
import { TrialBalanceTable } from "./TrialBalance.tsx";

export const route: Route = {
  pages: ["osv"],
  render: (company) => (
    <Report<TrialBalance> company={company} page="osv" current="osv" bar="period"
      title={(d) => d.labels.osv}>
      {(d) => <TrialBalanceTable data={d} />}
    </Report>
  ),
};
