/** What every `/api/c/<company>/<page>` answer has: the page around the figures (D258). */
import type { Period } from "../lib/address.ts";
import type { Calendar, Preset } from "../lib/period.ts";

export type Pair = { debit: string; credit: string };
export type Labels = Record<string, string>;

/** An item of the sidebar: the server's section (`web/sections`), its page, its title. */
export type NavItem = { section: string; page: string; title: string };

export type Answer = {
  language: string;
  company: string;
  many: boolean; // there are other companies to go back to
  period: Period;
  books: { code: string; name: string }[]; // empty: no parallel books
  labels: Labels;
  writable: boolean; // started with --write: the journal's documents can be entered
  nav: NavItem[]; // the sidebar, as the server's sections say
  presets: Preset[]; // the usual periods of the period window (D105)
  calendar: Calendar;
};

