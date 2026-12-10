/** The company's card (`/api/c/<company>/company`). */
import type { Answer } from "../../shared/api/answer.ts";
import { post } from "../../shared/api/http.ts";

export type CompanyCard = Answer & { card: { name: string; tin: string; mode: string } };

/** The name and the VÖEN as typed; the name kept (it is the company's address). */
export const saveCompany = (company: string, name: string, tin: string) =>
  post<{ name: string }>(company, "company", { name, tin });
