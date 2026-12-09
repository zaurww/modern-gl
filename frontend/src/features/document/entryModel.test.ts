import assert from "node:assert/strict";
import { test } from "node:test";
import { emptyLine, markOf, rowOfLine, type Line } from "./entryModel.ts";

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
