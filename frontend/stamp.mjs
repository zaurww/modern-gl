// After a build: the hash of the sources next to the bundle. tests/test_web.py computes it
// again — a changed source without a new bundle fails the tests (end of lines ignored).
import { createHash } from "node:crypto";
import { readFileSync, readdirSync, statSync, writeFileSync } from "node:fs";
import { join, relative } from "node:path";

export const SOURCES = ["index.html", "package.json", "package-lock.json", "tsconfig.json",
  "vite.config.ts", "src"];

function files(path) {
  if (!statSync(path).isDirectory()) return [path];
  return readdirSync(path).flatMap((name) => files(join(path, name)));
}

const hash = createHash("sha256");
for (const file of SOURCES.flatMap(files).map((f) => relative(".", f).split("\\").join("/")).sort()) {
  hash.update(file + "\n");
  hash.update(readFileSync(file).toString("latin1").replaceAll("\r\n", "\n"), "latin1");
  hash.update("\n");
}
writeFileSync("../src/modern_gl/web/static/sources.sha256", hash.digest("hex") + "\n");
