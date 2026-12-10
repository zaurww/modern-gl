/** «Компания» — the server's section `web/company`. */
import type { Route } from "../../shared/ui/route.ts";
import { Report } from "../../shared/ui/Report.tsx";
import type { CompanyCard } from "./api.ts";
import { CardForm } from "./CardForm.tsx";

export const route: Route = {
  pages: ["company"],
  render: (company) => (
    <Report<CompanyCard> company={company} page="company" current="company" bar="none"
      title={(d) => d.labels.company} subtitle={(d) => d.card.mode}>
      {(d) => <CardForm data={d} />}
    </Report>
  ),
};
