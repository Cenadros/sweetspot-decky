// What the panel decides today about the watts (plan block 04, before it), running its own lines from src/index.tsx on made-up
// cases: node --experimental-strip-types tests/frontend/recommendation-today.test.ts
// Lines that move or change make it fail on purpose: whoever changes what's recommended says so in the cases.
import { readFileSync } from "node:fs";
import { stripTypeScriptTypes } from "node:module";

const src = readFileSync(new URL("../../src/index.tsx", import.meta.url), "utf8");
const from = src.indexOf("  const labFor = (k: PresetKey) => {"), to = src.indexOf("  const useAuto = ", from);
if (from < 0 || to < 0) throw new Error("labFor … recTdp aren't where they were in src/index.tsx");
const body = stripTypeScriptTypes(src.slice(from, to));
const panel = new Function("lab", "fpsFor", "measured", "pr", "preset", "info", "pdc", "pdcPending", `${body}; return recTdp;`);

let failed = 0;
const cases = JSON.parse(readFileSync(new URL("../recommendation_cases.json", import.meta.url), "utf8"));
for (const c of cases) {
  const i = c.in, got = panel(i.lab ? { [i.preset]: i.lab } : {}, () => 40, i.measured ?? null,
    { tdp_w: i.profile, tdp_tuned: !!i.tuned }, i.preset, {}, i.pdc ? { auto: false, ...i.pdc } : null, null);
  const ok = got === c.today;
  if (!ok) failed++;
  console.log(`${ok ? "ok   " : "FAIL "} ${c.name}${ok ? "" : `: ${got} != ${c.today}`}`);
}
const differ = cases.filter((c: any) => c.today !== c.proposed[0]).length;
console.log(`\n${cases.length - failed}/${cases.length} passed; ${differ} would change with the design proposed`);
if (failed) process.exit(1);
