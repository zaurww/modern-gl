import assert from "node:assert/strict";
import { test } from "node:test";
import { emptyLine, markOf, pasteInto, rowOfLine, withLastTime, type Line, type Side } from "./entryModel.ts";

const filled = (amount: string): Line => ({ ...emptyLine(), amount });

test("a line the server names is the row of the form, empty rows skipped", () => {
  const lines = [filled("100"), emptyLine(), filled("200"), emptyLine()];
  assert.equal(rowOfLine(lines, 1), 0);
  assert.equal(rowOfLine(lines, 2), 2); // the second line sent is the third row
  assert.equal(rowOfLine(lines, 3), null);
  assert.equal(rowOfLine(lines, null), null);
});

test("a mark keeps the cell and the words", () => {
  const mark = markOf([emptyLine(), filled("5")], { line: 1, cell: "amount", message: "m" });
  assert.deepEqual(mark, { row: 1, cell: "amount", message: "m" });
});

const side = (id: number): Side => ({
  account: { id, label: String(id), short: String(id), subconto: [], currency: 0, counted: false, invoice: false },
  subconto: [null, null, null],
});

test("the last time fills the other side and the memo, never over what is there", () => {
  const line: Line = { ...emptyLine(), debit: side(531) };
  const filled = withLastTime(line, "debit", side(221), "Оплата B");
  assert.equal(filled?.credit.account?.id, 221);
  assert.equal(filled?.memo, "Оплата B");
  assert.equal(withLastTime({ ...line, credit: side(222) }, "debit", side(221), "x"), null);
  assert.equal(withLastTime({ ...line, memo: "свой" }, "debit", side(221), "x")?.memo, "свой");
});

test("pasted lines fill the empty rows from the current one, the rest come after", () => {
  const a = filled("1"), b = filled("2"), x = filled("x"), y = filled("y");
  assert.deepEqual(pasteInto([a, emptyLine()], 1, [x, y]), [a, x, y]);
  assert.deepEqual(pasteInto([a, b], 0, [x]), [a, b, x]); // nothing typed over
  assert.deepEqual(pasteInto([emptyLine()], null, [x]), [x]); // the empty last row is taken
});
