/** «Карточка счёта»: the lines of `answers.account_card` with the running balance. */
import { amount } from "../../shared/lib/amount.ts";
import { companyPath } from "../../shared/lib/address.ts";
import type { AccountCard as Data, CardLine } from "./api.ts";
import type { Tools } from "../../shared/ui/Report.tsx";
import { day } from "../../shared/lib/day.ts";

const Num = ({ value }: { value: string }) => <td className="num">{amount(value)}</td>;

function Line({ company, line }: { company: string; line: CardLine }) {
  return (
    <tr>
      <td className="day">{day(line.date)}</td>
      <td><a className="link" href={companyPath(company, `doc/${line.document}`)}>{line.document}</a></td>
      <td>{line.memo}</td>
      <td>{line.corr_account}</td>
      <Num value={line.debit} />
      <Num value={line.credit} />
      <Num value={line.balance} />
    </tr>
  );
}

export function AccountCardTable({ data }: { data: Data }) {
  const { labels, card } = data;
  const head = [labels.date, labels.number, labels.memo, labels.corrAccount];
  return (
    <>
      <div className="wrap">
        <table className="full">
          <thead>
            <tr>
              {head.map((name) => <th key={name}>{name}</th>)}
              {[labels.debit, labels.credit, labels.balance].map((name) => <th key={name} className="num">{name}</th>)}
            </tr>
          </thead>
          <tbody>
            <tr className="group">
              <td colSpan={6}>{labels.opening}</td>
              <Num value={card.opening_balance} />
            </tr>
            {card.lines.map((line, i) => <Line key={`${line.document}-${i}`} company={data.company} line={line} />)}
            <tr className="total">
              <td colSpan={6}>{labels.closing}</td>
              <Num value={card.closing_balance} />
            </tr>
          </tbody>
        </table>
      </div>
      {card.left_out > 0 && <p className="note">{labels.leftOut.replace("{n}", String(card.left_out))}</p>}
    </>
  );
}

/** The card of one counterparty: the way back to the whole account, the period kept. */
export function WholeAccount({ data, tools }: { data: Data; tools: Tools }) {
  if (!data.card.subconto_names) return null;
  const whole = tools.address({ subconto: "" });
  return (
    <a className="step" href={whole} onClick={(e) => { e.preventDefault(); tools.go(whole); }}>
      {data.labels.wholeAccount}
    </a>
  );
}
