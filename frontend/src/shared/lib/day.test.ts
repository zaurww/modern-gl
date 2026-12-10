// node --test (npm test)
import assert from "node:assert/strict";
import { test } from "node:test";
import { day } from "./day.ts";

test("a day is written as in the program", () => {
  assert.equal(day("2026-01-05"), "05.01.2026");
  assert.equal(day("05.01.2026"), "05.01.2026");
  assert.equal(day(""), "");
});
