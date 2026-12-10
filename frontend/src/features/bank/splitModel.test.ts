import assert from "node:assert/strict";
import { test } from "node:test";
import type { SplitPart } from "./splitApi.ts";
import { balanced, left } from "./splitModel.ts";

const part = (amount: string, invoice = ""): SplitPart => ({ account: null, analytics: null, invoice, amount, memo: "" });

test("what is left of 1 000.00", () => {
  assert.equal(left([part("600"), part("300")], "1000.00"), 10000);
  assert.equal(left([part("600"), part("500")], "1000.00"), -10000);
  assert.equal(left([part("6x")], "1000.00"), null);
});

test("the one part made smaller: the rest is a new part", () => {
  const next = balanced([part("600", "MT1")], "1000.00", 0);
  assert.deepEqual(next.map((p) => [p.amount, p.invoice]), [["600", "MT1"], ["400.00", ""]]);
});

test("a part before the last changed: the last takes the rest", () => {
  const next = balanced([part("700"), part("400.00")], "1000.00", 0);
  assert.deepEqual(next.map((p) => p.amount), ["700", "300.00"]);
});

test("too much is left as it is, to be seen", () => {
  const parts = [part("1200"), part("400.00")];
  assert.equal(balanced(parts, "1000.00", 0), parts);
  assert.equal(balanced([part("1100")], "1000.00", 0).length, 1);
});
