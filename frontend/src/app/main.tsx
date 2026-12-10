/** The pages in React (D258): the server answers their figures at `/api`; which feature draws
 * a company's address — `routes.ts`; «Все компании» belongs to no company. */
import { StrictMode } from "react";
import { createRoot } from "react-dom/client";
import { Companies } from "../features/companies/Companies.tsx";
import { pageOf } from "../shared/lib/address.ts";
import { routeOf } from "./routes.ts";

const address = pageOf(location.pathname);
const route = address && routeOf(address.page);
createRoot(document.getElementById("root")!).render(
  <StrictMode>
    {location.pathname === "/companies" ? <Companies />
      : address && route?.render(address.company, address.page, address.rest)}
  </StrictMode>,
);
