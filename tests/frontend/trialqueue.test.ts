// A controlled trial's queue of writes into Steam (src/trialqueue.ts, block U2.2) with Steam and the backend faked.
// Run: node --experimental-strip-types tests/frontend/trialqueue.test.ts (CI: the frontend job).
// Codex review of ba6b72e, 2: a queued write is checked right before it is written, and never written otherwise.
import { trialQueue, type TrialWant } from "../../src/trialqueue.ts";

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
const tick = () => new Promise((r) => setTimeout(r, 0));

/** Steam (the game on screen, its profile, the power limit it holds) and the backend's check. */
function steam(opts: { standing?: (w: TrialWant) => boolean; refuse?: boolean; slowCheck?: boolean } = {}) {
  const st = { current: 0, ready: true, tdp: 17, written: [] as number[], answers: [] as any[], checks: 0 };
  let release: (() => void) | null = null;
  const q = trialQueue({
    current: () => st.current,
    ready: (a) => st.ready && st.current === a,
    check: async (_a, w) => {
      st.checks++;
      if (opts.slowCheck) await new Promise<void>((r) => (release = r));
      return opts.standing ? opts.standing(w) : true;
    },
    write: (_a, w) => {
      if (opts.refuse) throw new Error("Steam refused");
      const before = { tdp: st.tdp };
      st.tdp = w.watts;
      st.written.push(w.watts);
      return before;
    },
    answer: (_a, d) => st.answers.push(d),
  });
  return { st, q, release: () => release && release() };
}
const W = (req: number, watts: number, tid = "t1"): TrialWant => ({ tid, req, watts });

await test("written only while its game is on screen with the profile loaded", async () => {
  const { st, q } = steam();
  q.want(5, W(1, 15));
  await tick();
  eq(st.written, [], "no game on screen");
  st.current = 6;
  await q.flush();
  eq(st.written, [], "another game");
  st.current = 5;
  st.ready = false;
  await q.flush();
  eq(st.written, [], "profile still loading");
  st.ready = true;
  await q.flush();
  eq([st.written, st.answers], [[15], [{ tid: "t1", req: 1, watts: 15, before: { tdp: 17 } }]]);
  await q.flush();
  eq(st.written, [15], "once");
});

await test("a newer order replaces an older one; a drop of the trial removes it, another trial's doesn't", async () => {
  const { st, q } = steam();
  q.want(5, W(1, 15));
  q.want(5, W(2, 17));
  q.want(5, { tid: "other", req: 0, watts: 0, drop: true });
  eq(q.pending().length, 1, "another trial's drop");
  st.current = 5;
  await q.flush();
  eq(st.written, [17], "only the newest");
  q.want(6, W(3, 15));
  q.want(6, { tid: "t1", req: 0, watts: 0, drop: true });
  st.current = 6;
  await q.flush();
  eq([st.written, q.pending()], [[17], []], "dropped: never written");
});

await test("an order the backend says no longer stands is never written", async () => {
  const { st, q } = steam({ standing: (w) => w.req !== 1 });
  st.current = 5;
  q.want(5, W(1, 17));
  await tick();
  eq([st.written, st.answers, q.pending()], [[], [], []]);
  q.want(5, W(2, 17));
  await tick();
  eq(st.written, [17]);
});

await test("replaced while the backend was being asked: the newer order is asked and written", async () => {
  const s = steam({ slowCheck: true });
  s.st.current = 5;
  s.q.want(5, W(1, 15));
  await tick();
  s.q.want(5, W(2, 17));
  s.release();
  await tick();
  await tick();
  s.release();
  await tick();
  eq([s.st.written, s.st.checks], [[17], 2]);
});

await test("the game leaves the screen while asking: not written, asked again when it is back", async () => {
  const s = steam({ slowCheck: true });
  s.st.current = 5;
  s.q.want(5, W(1, 15));
  await tick();
  s.st.current = 0;
  s.release();
  await tick();
  eq([s.st.written, s.q.pending().length], [[], 1]);
  s.st.current = 5;
  void s.q.flush();
  await tick();
  s.release();
  await tick();
  eq([s.st.written, s.st.checks], [[15], 2]);
});

await test("Steam refuses: answered as failed with its number", async () => {
  const { st, q } = steam({ refuse: true });
  st.current = 5;
  q.want(5, W(4, 15));
  await tick();
  eq(st.answers, [{ tid: "t1", req: 4, failed: true }]);
});

await test("the backend can't be asked: kept, not written", async () => {
  const st = { written: [] as number[] };
  const q = trialQueue({
    current: () => 5,
    ready: () => true,
    check: async () => {
      throw new Error("backend down");
    },
    write: (_a, w) => (st.written.push(w.watts), {}),
    answer: () => {},
  });
  q.want(5, W(1, 15));
  await tick();
  eq([st.written, q.pending().length], [[], 1]);
});

await test("a reload starts with nothing queued", async () => {
  const { q } = steam();
  eq(q.pending(), []);
});

console.log(`\n${passed}/${passed + failed} passed`);
if (failed) process.exit(1);
