// node --test (npm test)
import assert from "node:assert/strict";
import { test } from "node:test";
import { add, allOrNone, kept, none, toggle } from "./marks.ts";

const rows = ["a", "b", "c", "d", "e"];
const ticked = (m: { keys: ReadonlySet<string> }) => [...m.keys].sort().join("");

test("a click ticks a row, another one unticks it", () => {
  const one = toggle(none, "b", rows, false);
  assert.equal(ticked(one), "b");
  assert.equal(ticked(toggle(one, "b", rows, false)), "");
});

test("Shift and a click tick every row from the last click", () => {
  const range = toggle(toggle(none, "b", rows, false), "d", rows, true);
  assert.equal(ticked(range), "bcd");
  // upwards too; and a range unticks when the clicked row was ticked
  assert.equal(ticked(toggle(toggle(none, "d", rows, false), "a", rows, true)), "abcd");
  assert.equal(ticked(toggle(range, "c", rows, true)), "b");
  // Shift without a click before it: only the row
  assert.equal(ticked(toggle(none, "c", rows, true)), "c");
});

test("the heading's tick: all, or none when all are ticked", () => {
  const all = allOrNone(toggle(none, "a", rows, false), rows);
  assert.equal(ticked(all), "abcde");
  assert.equal(ticked(allOrNone(all, rows)), "");
  assert.equal(ticked(allOrNone(none, [])), "");
});

test("the found rows are ticked too; a row that went leaves the marks", () => {
  const some = add(toggle(none, "a", rows, false), ["c", "d"]);
  assert.equal(ticked(some), "acd");
  assert.equal(ticked(kept(some, ["a", "b", "c"])), "ac");
  assert.equal(kept(some, rows), some); // nothing went: the same marks
});
