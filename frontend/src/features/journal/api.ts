/** The journal of documents (`/api/c/<company>/journal`). */
import type { Answer } from "../../shared/api/answer.ts";

export type JournalLine = {
  number: number;
  date: string;
  memo: string;
  status: string;
  draft: boolean;
  total: string;
};

export type Journal = Answer & { documents: JournalLine[]; left_out: number };
