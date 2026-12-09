/** «Журнал» — the server's section `web/journal`. */
import { companyPath } from "../../shared/lib/address.ts";
import type { Route } from "../../shared/ui/route.ts";
import { Report } from "../../shared/ui/Report.tsx";
import type { Journal } from "./api.ts";
import { JournalTable, Search } from "./Journal.tsx";

export const route: Route = {
  pages: ["journal"],
  render: (company) => (
    <Report<Journal> company={company} page="journal" current="journal" bar="dates"
      title={(d) => d.labels.journal} barExtra={(d, tools) => <Search data={d} tools={tools} />}
      action={(d) => d.writable && (
        <a className="primary" href={companyPath(company, "doc/new")}>{d.labels.addDocument}</a>
      )}>
      {(d) => <JournalTable data={d} />}
    </Report>
  ),
};
