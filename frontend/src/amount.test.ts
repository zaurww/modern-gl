// node --test (npm test)
import assert from "node:assert/strict";
import { test } from "node:test";
import { amount } from "./amount.ts";

test("an amount is shown as in the reports", () => {
  assert.equal(amount("1234567.50"), "1 234 567.50");
  assert.equal(amount("-200.00"), "(200.00)");
  assert.equal(amount("0.00"), "");
  assert.equal(amount("999.99"), "999.99");
  assert.equal(amount("1000"), "1 000");
});
