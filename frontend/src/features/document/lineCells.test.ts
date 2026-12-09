import assert from "node:assert/strict";
import { test } from "node:test";
import { body, emptyLine, total, type Form, type Line, type Side } from "./entryModel.ts";
import { countedByRow, counts, currencyAfter, currencyCells, invoiceSide, namesInvoice } from "./lineCells.ts";

const usd = { id: 1, label: "USD" };
const side = (id: number, currency = 0, counted = false, element: Side["subconto"][number] = null, invoice = false): Side => ({
  account: { id, label: String(id), short: String(id), subconto: [], currency, counted, invoice },
  subconto: [element, null, null],
});
const line = (debit: Side, credit: Side, rest: Partial<Line> = {}): Line => ({ ...emptyLine(), debit, credit, ...rest });

test("the currency cells follow the accounts the server describes", () => {
  assert.equal(currencyCells(line(side(221), side(301))), "none");
  assert.equal(currencyCells(line(side(52, 1), side(301))), "all"); // 52: only in a currency
  assert.equal(currencyCells(line(side(60, 2), side(221))), "choose"); // 60: may be in one
  assert.equal(currencyCells(line(side(60, 2), side(221), { currency: usd })), "all");
});

test("a counted account brings the quantity", () => {
  assert.equal(counts(line(side(1, 0, true), side(531))), true);
  assert.equal(counts(line(side(221), side(301))), false);
});

test("an element in a currency brings it on a currency account only", () => {
  const account = side(52, 1, false, { id: 9, label: "USD account", currency: usd });
  assert.deepEqual(currencyAfter(emptyLine(), account), usd);
  const manat = side(531, 0, false, { id: 9, label: "x", currency: usd });
  assert.equal(currencyAfter(emptyLine(), manat), null);
});

const form: Form = { number: null, date: "2026-03-05", memo: "", lines: [] };

test("cells a line does not show are not sent", () => {
  const typed = { currency: usd, currency_amount: "1000", rate: "1.7", quantity: "3" };
  const [sent] = body(form, "2026-03-05", "", [line(side(221), side(301), { ...typed, amount: "5" })], "post").lines;
  assert.deepEqual([sent.currency, sent.currency_amount, sent.rate, sent.quantity], [null, "", "", ""]);
  const [inUsd] = body(form, "2026-03-05", "", [line(side(52, 1), side(301), typed)], "post").lines;
  assert.deepEqual([inUsd.currency, inUsd.currency_amount, inUsd.rate], [1, "1000", "1.7"]);
});

test("the total takes the amount the server counted where none is typed", () => {
  const lines = [line(side(52, 1), side(301), { currency_amount: "1000" }), emptyLine(), line(side(221), side(301), { amount: "5" })];
  const counted = countedByRow([0, 2], [{ amount: "1700.00", rate: "1.7000" }, null]);
  assert.equal(total(lines, (row) => counted.get(row)?.amount ?? null), 170500);
});

test("a line on a settlement names its e-qaimə; the number is sent only then", () => {
  const purchase = line(side(201), side(60, 0, false, null, true), { invoice: "MT1" });
  assert.equal(namesInvoice(purchase), true);
  assert.equal(invoiceSide(purchase), "credit");
  assert.equal(invoiceSide(line(side(60, 0, false, null, true), side(221))), "debit");
  const [sent] = body(form, "2026-03-05", "", [purchase], "post").lines;
  assert.equal(sent.invoice, "MT1");
  const [none] = body(form, "2026-03-05", "", [line(side(201), side(221), { invoice: "MT1", amount: "5" })], "post").lines;
  assert.equal(none.invoice, "");
});
