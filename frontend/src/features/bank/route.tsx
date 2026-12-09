/** «Банк и касса» (D78, D268) — the server's section `web/bank`. */
import type { Route } from "../../shared/ui/route.ts";
import { BankPage } from "./BankPage.tsx";

export const route: Route = {
  pages: ["bank"],
  render: (company, _page, rest) => <BankPage company={company} rest={rest} />,
};
