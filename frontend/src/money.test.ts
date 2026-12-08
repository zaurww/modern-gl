import assert from "node:assert/strict";
import { test } from "node:test";
import { fromMinor, toMinor } from "./money.ts";

test("a typed amount becomes kopeks", () => {
  assert.equal(toMinor("1 200,5"), 120050);
  assert.equal(toMinor("300"), 30000);
  assert.equal(toMinor("0.07"), 7);
  assert.equal(toMinor(""), 0);
  assert.equal(toMinor("12.345"), null);
  assert.equal(toMinor("1180*18"), null);
});

test("kopeks are shown as the reports' amounts", () => {
  assert.equal(fromMinor(120050), "1200.50");
  assert.equal(fromMinor(7), "0.07");
  assert.equal(fromMinor(-30000), "-300.00");
});
