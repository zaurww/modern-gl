import assert from "node:assert/strict";
import { test } from "node:test";
import type { ReviewGroup } from "./reviewApi.ts";
import { arranged, read, undecided, waits, withAccount, withKind, withLeft, written } from "./reviewModel.ts";

const group = (key: string, more: Partial<ReviewGroup> = {}): ReviewGroup => ({
  key, name: key, fullName: key, tin: "", direction: key.endsWith("|in") ? "in" : "out", in: "", out: "",
  kind: "supplier", nature: "supplier", account: "", without: 0, doubt: "", operations: [`${key}-1`, `${key}-2`], ...more,
});

test("a kind for the marked: their accounts go, the other way of a party keeps its kind", () => {
  const groups = [group("a|in"), group("a|out"), group("b|out")];
  const d = withKind(withAccount(undecided, ["a|in", "b|out"], 7), groups, ["a|in"], "customer");
  assert.deepEqual(d.kinds, { "a|in": "customer", "a|out": "supplier" });
  assert.deepEqual(d.accounts, { "b|out": 7 });
  assert.ok(d.confirmed.has("a|in") && !d.confirmed.has("a|out"));
});

test("a row stays in its place when its doubt is answered or the server sorts anew", () => {
  const first = [group("x|in", { doubt: "?" }), group("y|out"), group("z|out")];
  const now = [group("z|out"), group("y|out", { without: 1 }), group("x|in")];
  const all = arranged(now, first, "all");
  assert.deepEqual([all.doubts.map((g) => g.key), all.rest.map((g) => g.key)], [["x|in"], ["y|out", "z|out"]]);
  assert.deepEqual(arranged(now, first, "without").rest.map((g) => g.key), ["y|out"]);
});

test("a group left out waits for nothing; taken back — it waits again", () => {
  const g = group("x|in", { doubt: "?" });
  const out = withLeft(undecided, g.operations, true);
  assert.equal(waits(g, undecided), true);
  assert.equal(waits(g, out), false);
  assert.equal(waits(g, withLeft(out, ["x|in-1"], false)), true);
});

test("the decisions are kept as text and read back; text that is not decisions — undecided", () => {
  const d = withLeft(withAccount(withKind(undecided, [group("a|in")], ["a|in"], "customer"), ["b|out"], 7), ["a|in-1"], true);
  assert.deepEqual(read(written(d)), d);
  assert.equal(read(null), undecided);
  assert.equal(read("{}"), undecided);
});
