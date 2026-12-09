/** The page around a report: the sidebar and the header (as `web/layout.page`). */
import type { ReactNode } from "react";
import { companyPath, type Period } from "../lib/address.ts";
import type { Labels } from "../api/answer.ts";

export type Section = "osv" | "journal" | "bank";

type Props = {
  company: string;
  many: boolean;
  period: Period;
  labels: Labels;
  current: Section;
  title: string;
  subtitle: string;
  action?: ReactNode; // the one blue button of the page (D86)
  children: ReactNode;
};

export function Shell({ company, many, period, labels, current, title, subtitle, action, children }: Props) {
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
        {item("bank")}
        {many && <a className="item" href="/">{labels.allCompanies}</a>}
      </nav>
      <Main title={title} subtitle={subtitle} action={action}>{children}</Main>
    </>
  );
}

type MainProps = { title: string; subtitle: string; action?: ReactNode; children?: ReactNode };

export function Main({ title, subtitle, action, children }: MainProps) {
  return (
    <main>
      <div className="head">
        <h1>{title}</h1>
        {action}
      </div>
      <p className="sub">{subtitle}</p>
      {children}
    </main>
  );
}
