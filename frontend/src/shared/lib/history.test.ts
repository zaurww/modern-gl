import assert from "node:assert/strict";
import { test } from "node:test";
import { GROUP_PAUSE, record, redo, start, undo } from "./history.ts";

test("typing in one cell is one step; a pause or another cell starts the next", () => {
  let h = start("");
  h = record(h, "3", "amount", 1000);
  h = record(h, "30", "amount", 1200);
  h = record(h, "300", "amount", 1400);
  assert.deepEqual(h.past, [""]);
  h = record(h, "300 ", "amount", 1400 + GROUP_PAUSE); // a long pause
  assert.deepEqual(h.past, ["", "300"]);
  h = record(h, "x", "memo", 1400 + GROUP_PAUSE + 10);
  assert.deepEqual(h.past, ["", "300", "300 "]);
});

test("a step without a group is a step of its own", () => {
  let h = start(1);
  h = record(h, 2, null, 0);
  h = record(h, 3, null, 0);
  assert.deepEqual(h.past, [1, 2]);
});

test("undo goes back, redo forward, a new change forgets the way forward", () => {
  let h = record(record(start("a"), "b", null, 0), "c", null, 0);
  h = undo(h);
  assert.equal(h.present, "b");
  h = undo(undo(h)); // past the first: stays
  assert.equal(h.present, "a");
  h = redo(h);
  assert.equal(h.present, "b");
  h = record(h, "d", null, 0);
  assert.deepEqual([h.present, h.future], ["d", []]);
  assert.equal(redo(h), h);
});

test("the same state is no step", () => {
  const h = start("a");
  assert.equal(record(h, "a", null, 0), h);
});
