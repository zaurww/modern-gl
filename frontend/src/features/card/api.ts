/** The card of an account (`/api/c/<company>/card`), of one counterparty (contract) too. */
import type { Answer, Pair } from "../../shared/api/answer.ts";

export type CardLine = Pair & {
  date: string;
  document: number;
  memo: string;
  corr_account: string;
  balance: string;
};

export type AccountCard = Answer & {
  card: {
    account: string;
    subconto_names?: string[]; // the card of one counterparty (contract)
    opening_balance: string;
    closing_balance: string;
    lines: CardLine[];
    left_out: number;
  };
};
