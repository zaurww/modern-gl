/** «Коды привязки счетов» — the server's section `web/bindings` (D294). */
import type { Route } from "../../shared/ui/route.ts";
import { Report } from "../../shared/ui/Report.tsx";
import type { BindingsPage } from "./api.ts";
import { BindingsForm } from "./BindingsForm.tsx";

export const route: Route = {
  pages: ["bindings"],
  render: (company) => (
    <Report<BindingsPage> company={company} page="bindings" current="bindings" bar="none" narrow
      title={(d) => d.labels.bindings} subtitle={() => ""}>
      {(d) => <BindingsForm data={d} />}
    </Report>
  ),
};
