/** «Все компании» (`/api/companies`): the frame's page, it belongs to no company. */
import type { Labels } from "../../shared/api/answer.ts";
import { getPage, postPage } from "../../shared/api/http.ts";

export type CompanyItem = { name: string; page: string };
export type CompanyList = { language: string; labels: Labels; writable: boolean; companies: CompanyItem[] };
export type NewCompany = { name: string; tin: string; mode: "full" | "stock" };

export const readCompanies = (signal: AbortSignal) => getPage<CompanyList>("/companies", "", signal);

/** A new company file in the folder; its name and first page. */
export const createCompany = (body: NewCompany) =>
  postPage<{ company: string; page: string }>("/companies", body);
