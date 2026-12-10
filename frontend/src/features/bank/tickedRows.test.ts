import assert from "node:assert/strict";
import { test } from "node:test";
import { tickedRows } from "./tickedRows.ts";

const seen = {
  summary: "s",
  rows: [
    { reference: "a", ticked: true },
    { reference: "b", ticked: true },
    { reference: "k", ticked: null }, // in the books already: nothing to tick
  ],
};

test("a tick taken from one line leaves the others", () => {
  const next = tickedRows(seen, false, "a");
  assert.deepEqual(next.rows.map((r) => r.ticked), [false, true, null]);
  assert.equal(next.summary, "s");
  assert.equal(seen.rows[0].ticked, true); // what was shown is not changed in place
});

test("all or none: only the lines that can be ticked", () => {
  assert.deepEqual(tickedRows(seen, false).rows.map((r) => r.ticked), [false, false, null]);
  assert.deepEqual(tickedRows(tickedRows(seen, false), true).rows.map((r) => r.ticked), [true, true, null]);
});
