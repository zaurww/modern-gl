// node --test (npm test)
import assert from "node:assert/strict";
import { test } from "node:test";
import { describe, monthsLong, shift } from "./period.ts";

const MONTHS = ["Yanvar", "Fevral", "Mart", "Aprel", "May", "İyun", "İyul", "Avqust", "Sentyabr", "Oktyabr", "Noyabr", "Dekabr"];
const say = (from: string, to: string) => describe({ from, to }, MONTHS, "{n} rüb {year}");

test("a period is named as the program names it", () => {
  assert.equal(say("2026-10-01", "2026-10-31"), "Oktyabr 2026");
  assert.equal(say("2026-07-01", "2026-09-30"), "3 rüb 2026");
  assert.equal(say("2026-01-01", "2026-12-31"), "2026");
  assert.equal(say("2026-10-05", "2026-10-05"), "05.10.2026");
  assert.equal(say("2026-10-01", "2026-10-15"), "01.10 — 15.10.2026");
  assert.equal(say("2025-12-29", "2026-01-04"), "29.12.2025 — 04.01.2026");
  assert.equal(say("2026-02-01", "2026-04-30"), "01.02 — 30.04.2026"); // three months, not a quarter
});

test("‹ › step by the same kind of period", () => {
  assert.equal(monthsLong({ from: "2026-02-01", to: "2026-02-28" }), 1);
  assert.deepEqual(shift({ from: "2026-01-01", to: "2026-01-31" }, -1), { from: "2025-12-01", to: "2025-12-31" });
  assert.deepEqual(shift({ from: "2026-10-01", to: "2026-12-31" }, 1), { from: "2027-01-01", to: "2027-03-31" });
  assert.deepEqual(shift({ from: "2026-01-01", to: "2026-12-31" }, 1), { from: "2027-01-01", to: "2027-12-31" });
  assert.deepEqual(shift({ from: "2026-03-01", to: "2026-03-07" }, 1), { from: "2026-03-08", to: "2026-03-14" });
});
