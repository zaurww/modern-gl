/** The page around a report: the sidebar and the header (as `web/layout.page`). */
import type { ReactNode } from "react";
import { companyPath, type Period } from "./address.ts";
import type { Labels } from "./api.ts";

export type Section = "osv" | "journal";

type Props = {
  company: string;
  many: boolean;
  period: Period;
  labels: Labels;
  current: Section;
  title: string;
  subtitle: string;
  children: ReactNode;
};

export function Shell({ company, many, period, labels, current, title, subtitle, children }: Props) {
  const item = (section: Section) => (
    <a className={section === current ? "item on" : "item"} href={companyPath(company, section, period)}>
      {labels[section]}
    </a>
  );
  return (
    <>
      <nav>
        <a className="company" href="/">{company}</a>
        {item("osv")}
        {item("journal")}
        {many && <a className="item" href="/">{labels.allCompanies}</a>}
      </nav>
      <Main title={title} subtitle={subtitle}>{children}</Main>
    </>
  );
}

export function Main({ title, subtitle, children }: { title: string; subtitle: string; children?: ReactNode }) {
  return (
    <main>
      <h1>{title}</h1>
      <p className="sub">{subtitle}</p>
      {children}
    </main>
  );
}
