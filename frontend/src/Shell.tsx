/** The page around a report: the sidebar and the header (as `web/layout.page`). */
import type { ReactNode } from "react";
import { companyPath, type Period } from "./address.ts";
import type { Labels } from "./api.ts";

type Props = {
  company: string;
  many: boolean;
  period: Period;
  labels: Labels;
  title: string;
  subtitle: string;
  children: ReactNode;
};

export function Shell({ company, many, period, labels, title, subtitle, children }: Props) {
  return (
    <>
      <nav>
        <a className="company" href="/">{company}</a>
        <a className="item on" href={companyPath(company, "osv", period)}>{labels.osv}</a>
        <a className="item" href={companyPath(company, "journal", period)}>{labels.journal}</a>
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
