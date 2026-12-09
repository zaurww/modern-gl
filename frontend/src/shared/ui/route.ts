/** A feature's pages: the first parts of their addresses (`/c/<company>/<page>/…`) and what
 * draws them. The server says which pages there are — its sections (`web/sections`); a page of
 * the server without a route here fails `tests/test_web_sections.py`. */
import type { ReactNode } from "react";

export type Route = {
  pages: string[];
  render: (company: string, page: string, rest: string[]) => ReactNode;
};
