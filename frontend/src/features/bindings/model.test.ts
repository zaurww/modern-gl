import assert from "node:assert/strict";
import { test } from "node:test";
import type { Block } from "./api.ts";
import { picked, rowsOf, shown } from "./model.ts";

const row = (key: string, id: number | null) => ({
  key, label: key, hint: "", nothing: "", account: id === null ? null : { id, label: `a${id}` },
});
const bank: Block = {
  section: "bank",
  title: "Bank",
  groups: [
    { title: "kinds", hint: "", rows: [row("kind:supplier", 7), row("role:bank_fee", null)] },
    { title: "taxes", hint: "", rows: [] },
  ],
};

test("a block sends every row by its key", () => {
  assert.deepEqual(rowsOf(bank), { "kind:supplier": 7, "role:bank_fee": null });
});

test("picking an account changes that row only", () => {
  const changed = picked(bank, "role:bank_fee", { id: 9, label: "a9" });
  assert.deepEqual(rowsOf(changed), { "kind:supplier": 7, "role:bank_fee": 9 });
  assert.deepEqual(rowsOf(bank), { "kind:supplier": 7, "role:bank_fee": null });
});

test("a block without rows is not shown", () => {
  assert.equal(shown(bank), true);
  assert.equal(shown({ ...bank, groups: [{ title: "x", hint: "", rows: [] }] }), false);
});
