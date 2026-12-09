import assert from "node:assert/strict";
import { test } from "node:test";
import { kept, keyOf, restored } from "./autosave.ts";
import { emptyLine, type Draft } from "./entryModel.ts";

const draft: Draft = { date: "2026-03-05", memo: "Оплата B", lines: [{ ...emptyLine(), amount: "300" }] };

test("what was typed over the same document comes back", () => {
  assert.deepEqual(restored(kept("v1", draft), "v1"), draft);
});

test("the document changed on the server since: the typing does not come back over it", () => {
  assert.equal(restored(kept("v1", draft), "v2"), null);
});

test("nothing kept, or something broken: nothing comes back", () => {
  assert.equal(restored(null, "v1"), null);
  assert.equal(restored("{not json", "v1"), null);
});

test("a new document and a draft are kept apart, per company", () => {
  assert.notEqual(keyOf("Alfa", null), keyOf("Alfa", 7));
  assert.notEqual(keyOf("Alfa", 7), keyOf("Beta", 7));
});
