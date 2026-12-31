// The panel's FPS limit flow (src/fpscap.ts) with fake backend calls. Run: node --experimental-strip-types
// tests/frontend/fpscap.test.ts (CI: the frontend job). Codex review of a0f36ee: accepted is not applied.
import { applyFpsCap, fpsRecord, type FpsConfig, type FpsDeps } from "../../src/fpscap.ts";

let passed = 0, failed = 0;
async function test(name: string, f: () => Promise<void>) {
  try {
    await f();
    passed++;
    console.log(`ok    ${name}`);
  } catch (e) {
    failed++;
    console.log(`FAIL  ${name}\n${(e as Error).stack}`);
  }
}
function eq(a: unknown, b: unknown, msg = "") {
  if (JSON.stringify(a) !== JSON.stringify(b)) throw new Error(`${msg}: ${JSON.stringify(a)} != ${JSON.stringify(b)}`);
}

/** A fake backend: set_fps_cap's answer, then the fps_limit config game_status gives on each read. */
function backend(answer: boolean | "throw", reads: FpsConfig[], opts: { readThrows?: number[] } = {}) {
  const calls = { set: 0, reads: 0, slept: 0 };
  const deps: FpsDeps = {
    setFpsCap: async () => {
      calls.set++;
      if (answer === "throw") throw new Error("backend down");
      return answer;
    },
    readConfig: async () => {
      const i = calls.reads++;
      if (opts.readThrows?.includes(i)) throw new Error("read failed");
      return reads[Math.min(i, reads.length - 1)];
    },
    sleep: async (ms) => {
      calls.slept += ms;
    },
  };
  return { deps, calls };
}

const WAIT_OPEN: FpsConfig = { recommended: 40, current: null, matches: false, applied: false, wait: "open" };
const WAIT_STEAM: FpsConfig = { recommended: 40, current: 30, matches: false, applied: false, wait: "confirm" };
const DONE: FpsConfig = { recommended: 40, current: 40, matches: true, applied: true, wait: null };
const OLD_OTHER: FpsConfig = { recommended: 40, current: 30, matches: false, applied: true, wait: null };
const PLAYERS: FpsConfig = { recommended: 40, current: 40, matches: true, applied: false, wait: null };

await test("game closed: accepted is reported as applied when the game opens", async () => {
  const { deps, calls } = backend(true, [WAIT_OPEN]);
  const r = await applyFpsCap(deps, 1, 40, false);
  eq(r, "open");
  eq(fpsRecord(r), null, "nothing recorded: not applied yet");
  eq(calls.slept, 0, "no waiting with the game closed");
});

await test("opened since the panel looked: the backend says it waits for Steam, so it's waited for", async () => {
  const { deps, calls } = backend(true, [WAIT_STEAM, DONE]);
  eq(await applyFpsCap(deps, 1, 40, false), "confirmed");
  eq(calls.reads, 2);
});

await test("closed since the panel looked: the backend says it waits for the launch, and so it's said; one it says only at first doesn't count", async () => {
  eq(await applyFpsCap(backend(true, [WAIT_STEAM, WAIT_OPEN]).deps, 1, 40, true), "open");
  eq(await applyFpsCap(backend(true, [WAIT_OPEN, WAIT_STEAM]).deps, 1, 40, true), "confirm", "opened, and the backend hadn't seen it yet");
  eq(await applyFpsCap(backend(true, [WAIT_OPEN, WAIT_OPEN, DONE]).deps, 1, 40, true), "confirmed");
});

await test("game open: applied only once Steam confirms this value", async () => {
  const { deps, calls } = backend(true, [WAIT_STEAM, WAIT_STEAM, DONE]);
  const r = await applyFpsCap(deps, 1, 40, true);
  eq(r, "confirmed");
  eq(fpsRecord(r), { ok: true });
  eq(calls.reads, 3);
});

await test("game open, Steam never confirms: waiting, never applied", async () => {
  const { deps } = backend(true, [WAIT_STEAM]);
  const r = await applyFpsCap(deps, 1, 40, true);
  eq(r, "confirm");
  eq(fpsRecord(r), null);
});

await test("an older confirmation of another value doesn't confirm this request", async () => {
  const { deps } = backend(true, [OLD_OTHER]);
  eq(await applyFpsCap(deps, 1, 40, true), "confirm");
});

await test("the player's own value isn't SweetSpot's write", async () => {
  const { deps } = backend(true, [PLAYERS]);
  eq(await applyFpsCap(deps, 1, 40, true), "confirm");
});

await test("set_fps_cap answering false is a failure", async () => {
  const { deps, calls } = backend(false, [DONE]);
  const r = await applyFpsCap(deps, 1, 40, true);
  eq(r, "failed");
  eq(fpsRecord(r), { ok: false, reason: "rejected" });
  eq(calls.reads, 0, "no stale success read after a refusal");
});

await test("an exception is a failure", async () => {
  const { deps } = backend("throw", [DONE]);
  eq(await applyFpsCap(deps, 1, 40, false), "failed");
});

await test("a failing read while waiting doesn't count as confirmed", async () => {
  const { deps } = backend(true, [WAIT_STEAM, WAIT_STEAM, DONE], { readThrows: [1] });
  eq(await applyFpsCap(deps, 1, 40, true), "confirmed");
  const b = backend(true, [WAIT_STEAM], { readThrows: [0, 1, 2, 3] });
  eq(await applyFpsCap(b.deps, 1, 40, true), "confirm");
});

await test("retry after an earlier failure: a wait keeps it, a confirmation clears it", async () => {
  // first attempt refused: recorded as a failure
  let r = await applyFpsCap(backend(false, []).deps, 1, 40, true);
  eq(fpsRecord(r), { ok: false, reason: "rejected" });
  // retry with the game closed: accepted, waits for the launch -> nothing recorded, the failure stays
  r = await applyFpsCap(backend(true, [WAIT_OPEN]).deps, 1, 40, false);
  eq([r, fpsRecord(r)], ["open", null]);
  // retry with the game open, Steam slow: still nothing recorded
  r = await applyFpsCap(backend(true, [WAIT_STEAM]).deps, 1, 40, true);
  eq([r, fpsRecord(r)], ["confirm", null]);
  // Steam confirms: now it is recorded as applied
  r = await applyFpsCap(backend(true, [WAIT_STEAM, DONE]).deps, 1, 40, true);
  eq([r, fpsRecord(r)], ["confirmed", { ok: true }]);
});

await test("removing the limit (Restore) isn't waited for", async () => {
  const { deps, calls } = backend(true, [WAIT_STEAM]);
  eq(await applyFpsCap(deps, 1, null, true), "confirm");
  eq(calls.slept, 0);
});

console.log(`\n${passed}/${passed + failed} passed`);
if (failed) process.exit(1);
