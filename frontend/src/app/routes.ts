/** The routes of the features: the first part of an address → the feature that draws it. A new
 * feature — its `route.tsx` here; the server's sections and these routes are checked against
 * each other (`tests/test_web_sections.py`). */
import { route as bank } from "../features/bank/route.tsx";
import { route as bindings } from "../features/bindings/route.tsx";
import { route as card } from "../features/card/route.tsx";
import { route as company } from "../features/company/route.tsx";
import { route as doc } from "../features/document/route.tsx";
import { route as journal } from "../features/journal/route.tsx";
import { route as osv } from "../features/osv/route.tsx";
import type { Route } from "../shared/ui/route.ts";

const ROUTES: Route[] = [osv, card, journal, doc, bank, company, bindings];

export function routeOf(page: string): Route | undefined {
  return ROUTES.find((r) => r.pages.includes(page));
}
