/** The trial balance (`/api/c/<company>/osv`) and the rows under a row (`…/split`, D190). */
import { Problem, type Answer, type Pair } from "../../shared/api/answer.ts";

export type Sums = { opening: Pair; turnover: Pair; closing: Pair };
export type Row = Sums & { code: string; name: string; group: boolean; depth: number; kinds: Kind[] };
export type TrialBalance = Answer & { rows: Row[]; total: Sums };

/** What a row can be split by (D190): a subconto position, the corr accounts, the months. */
export type Kind = { kind: string; name: string };
export type StepValue = number | string | null;
export type Step = [string, StepValue];
/** What the card of a split row is opened for: the counterparty (contract), a month's dates. */
export type CardOf = { subconto: (number | null)[]; from: string; to: string };
export type SplitRow = Sums & {
  kind: string;
  value: StepValue;
  code: string;
  name: string;
  kinds: Kind[];
  card: CardOf;
};
export type Split = { account: string; steps: Step[]; by: string; rows: SplitRow[]; left_out: number };

/** The rows under a row of the trial balance: `/api/c/<company>/split`. */
export async function loadSplit(company: string, query: Record<string, string>): Promise<Split> {
  const search = new URLSearchParams(query).toString();
  const response = await fetch(`/api/c/${encodeURIComponent(company)}/split?${search}`);
  const data = await response.json();
  if (!response.ok) throw new Problem(data.error, data.labels ?? {});
  return data as Split;
}
