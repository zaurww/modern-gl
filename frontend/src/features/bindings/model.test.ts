import assert from "node:assert/strict";
import { test } from "node:test";
import type { Block, Row } from "./api.ts";
import { counts, opens, picked, rowsOf, shown } from "./model.ts";

const row = (key: string, id: number | null, state: Row["state"]): Row => ({
  key, label: key, hint: "", nothing: "", account: id === null ? null : { id, label: `a${id}` }, state,
  without: state === "ask" ? "ask" : "auto",
});
const bank: Block = {
  section: "bank",
  title: "Bank",
  offer: null,
  groups: [
    { title: "kinds", hint: "", rows: [row("kind:supplier", 7, "set"), row("role:bank_fee", null, "ask")] },
    { title: "own", hint: "", rows: [row("own:1", null, "auto")] },
    { title: "taxes", hint: "", rows: [] },
  ],
};

test("a block sends only the rows changed", () => {
  assert.deepEqual(rowsOf(bank, new Set()), {});
  assert.deepEqual(rowsOf(bank, new Set(["role:bank_fee"])), { "role:bank_fee": null });
});

test("picking an account changes that row only, and its state", () => {
  const changed = picked(bank, "role:bank_fee", { id: 9, label: "a9" });
  assert.deepEqual(rowsOf(changed, new Set(["kind:supplier", "role:bank_fee"])), { "kind:supplier": 7, "role:bank_fee": 9 });
  assert.equal(changed.groups[0].rows[1].state, "set");
  const back = picked(changed, "role:bank_fee", null);
  assert.equal(back.groups[0].rows[1].state, "ask");
  assert.equal(bank.groups[0].rows[1].account, null);
});

test("a group says how many rules are whose", () => {
  assert.deepEqual(counts(bank.groups[0]), { set: 1, auto: 0, ask: 1 });
});

test("a group of the program's own choices stays folded, the first never", () => {
  assert.equal(opens(bank.groups[1], false), false);
  assert.equal(opens(bank.groups[1], true), true);
  assert.equal(opens(bank.groups[0], false), true);
});

test("a block without rows is not shown", () => {
  assert.equal(shown(bank), true);
  assert.equal(shown({ ...bank, groups: [{ title: "x", hint: "", rows: [] }] }), false);
});
