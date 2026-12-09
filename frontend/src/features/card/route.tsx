/** «Карточка счёта» — the server's section `web/card`; in the sidebar it is the trial balance's. */
import type { Route } from "../../shared/ui/route.ts";
import { Report } from "../../shared/ui/Report.tsx";
import type { AccountCard } from "./api.ts";
import { AccountCardTable, WholeAccount } from "./AccountCard.tsx";

export const route: Route = {
  pages: ["card"],
  render: (company) => {
    const account = new URLSearchParams(location.search).get("account") ?? "";
    return (
      <Report<AccountCard> company={company} page="card" current="osv" bar="period"
        title={(d) => [`${d.labels.card} ${account}`, ...(d.card.subconto_names ?? [])].join(" · ")}
        barExtra={(d, tools) => <WholeAccount data={d} tools={tools} />}>
        {(d) => <AccountCardTable data={d} />}
      </Report>
    );
  },
};
