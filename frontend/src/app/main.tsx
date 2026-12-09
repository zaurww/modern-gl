/** The pages of a company in React (D258): the server answers their figures at `/api`; which
 * feature draws an address — `routes.ts`. */
import { StrictMode } from "react";
import { createRoot } from "react-dom/client";
import { pageOf } from "../shared/lib/address.ts";
import { routeOf } from "./routes.ts";

const address = pageOf(location.pathname);
const route = address && routeOf(address.page);
createRoot(document.getElementById("root")!).render(
  <StrictMode>{address && route?.render(address.company, address.page, address.rest)}</StrictMode>,
);
