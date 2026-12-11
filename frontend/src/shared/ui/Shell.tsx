/** The page around a report: the sidebar and the header (as `web/layout.page`). The sidebar
 * lists what the server says (`nav`): a new section of the server appears here by itself. */
import { useEffect, useState, type ReactNode } from "react";
import { createPortal } from "react-dom";
import { companyPath, type Period } from "../lib/address.ts";
import type { Labels, NavItem } from "../api/answer.ts";

type Props = {
  company: string;
  many: boolean;
  period: Period;
  labels: Labels;
  nav: NavItem[];
  current: string; // the section of the sidebar this page is in
  title: string;
  subtitle: string;
  action?: ReactNode; // the one blue button of the page (D86)
  narrow?: boolean; // a list of short columns only: as wide as they need (D290)
  children: ReactNode;
};

export function Shell({ company, many, period, labels, nav, current, title, subtitle, action, narrow, children }: Props) {
  const item = (n: NavItem) => (
    <a key={n.section} className={n.section === current ? "item on" : "item"}
      href={companyPath(company, n.page, period)}>
      {n.title}
    </a>
  );
  return (
    <>
      <nav>
        <a className="company" href="/companies">{company}</a>
        {nav.filter((n) => n.group !== "settings").map(item)}
        {many && <a className="item" href="/companies">{labels.allCompanies}</a>}
        {nav.some((n) => n.group === "settings") && <span className="heading">{labels.settings}</span>}
        {nav.filter((n) => n.group === "settings").map(item)}
      </nav>
      <Main title={title} subtitle={subtitle} action={action} narrow={narrow}>{children}</Main>
    </>
  );
}

const ACTIONS = "page-actions";

/** The header's buttons of a page whose state decides them (a file read, the portal loaded):
 * shown where every page keeps its one blue button (D86, D275), not in a bar of its own. */
export function HeaderAction({ children }: { children: ReactNode }) {
  const [place, setPlace] = useState<HTMLElement | null>(null);
  useEffect(() => setPlace(document.getElementById(ACTIONS)), []);
  return place && createPortal(children, place);
}

type MainProps = { title: string; subtitle: string; action?: ReactNode; narrow?: boolean; children?: ReactNode };

export function Main({ title, subtitle, action, narrow, children }: MainProps) {
  return (
    <main className={narrow ? "narrow" : undefined}>
      <div className="head">
        <h1>{title}</h1>
        {action && <div className="actions">{action}</div>}
        <div className="actions" id={ACTIONS} />
      </div>
      <p className="sub">{subtitle}</p>
      {children}
    </main>
  );
}
