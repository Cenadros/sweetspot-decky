// One FPS reading as the panel sends it to the backend (src/lab.ts): node --experimental-strip-types tests/frontend/lab.test.ts
import assert from "node:assert/strict";
import { readFps, toReading } from "../../src/lab.ts";

const w = [60, 58, 61, 40, 60, 61, 60, 60];
assert.deepEqual(toReading(w, "gamescope"), { avg: 57.5, low: 40, n: 8, source: "gamescope" });
assert.deepEqual(w, [60, 58, 61, 40, 60, 61, 60, 60], "the windows are left as they came");
assert.equal(toReading([60, 60, 60], "gamescope"), null, "too few");
assert.equal(toReading([60, 60, 60, 0, NaN, -1, Infinity], "panel"), null, "windows without FPS aren't windows at 0 FPS");
assert.deepEqual(toReading([9, 100, 100, 100], "panel")?.low, 9, "compared as numbers");

// gamescope's reader first; Power Control's only when it fails, and it says so
const calls: string[] = [];
let own: any = { windows: [60, 60, 60, 60] };
(globalThis as any).window = {
  DeckyBackend: { call: async (_r: string, who: string, m: string) => (calls.push(`${who}:${m}`), who === "SweetSpot" ? own : { fps: 30 }) },
};
assert.deepEqual(await readFps(1, 1), { avg: 60, low: 60, n: 4, source: "gamescope" });
own = { fps: null, windows: [] };
assert.equal(await readFps(1, 1), null, "it answered, with nothing on screen: nothing is made up from elsewhere");
assert.ok(calls.every((c) => c === "SweetSpot:sample_fps"), String(calls));
own = { error: "no protocol" };
assert.equal((await readFps(1, 2))?.source, "panel");
console.log("lab.test.ts: ok");
