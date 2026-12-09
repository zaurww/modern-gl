/** A document of the journal: seen, or entered (D259) — the server's section `web/document`;
 * its cells ask the section `web/cells`. In the sidebar it is the journal's. */
import type { Route } from "../../shared/ui/route.ts";
import { Report } from "../../shared/ui/Report.tsx";
import type { Document } from "./api.ts";
import { DocumentMenu } from "./DocumentMenu.tsx";
import { DocumentTable } from "./DocumentView.tsx";
import { DocumentEntry, type EntryData } from "./Entry.tsx";

export const route: Route = {
  pages: ["doc"],
  render: (company, _page, rest) => {
    if (rest[0] === "new") {
      return (
        <Report<EntryData> company={company} page="doc/new" current="journal" bar="none"
          title={(d) => d.labels.newDocument} subtitle={() => ""}>
          {(d) => <DocumentEntry data={d} />}
        </Report>
      );
    }
    return (
      <Report<Document> company={company} page={`doc/${rest[0]}`} current="journal" bar="none"
        title={(d) => `${d.labels.document} №${d.document.number}`}
        subtitle={(d) => [d.document.status === "draft" ? d.labels.draft : "", d.document.date, d.document.memo].filter(Boolean).join(" · ")}
        action={(d) => <DocumentMenu data={d} />}>
        {(d) => (d.form ? <DocumentEntry data={{ ...d, form: d.form }} /> : <DocumentTable data={d} />)}
      </Report>
    );
  },
};
