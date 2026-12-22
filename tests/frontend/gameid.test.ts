// The id "Learn this game" hands to Steam (src/gameid.ts), and that src/index.tsx uses it for opening and closing.
// Run: node --experimental-strip-types tests/frontend/gameid.test.ts (CI: frontend job).
import { readFileSync } from "node:fs";

let passed = 0, failed = 0;
async function test(name: string, f: () => Promise<void> | void) {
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
  if (a !== b) throw new Error(`${msg}: ${a} != ${b}`);
}

/** index.tsx's own "learn_cmd" lines, run against a made-up Steam that behaves as the real one did in F2: it opens a
 * game only by the id it knows it by, and says nothing otherwise */
async function steam() {
  const src = readFileSync(new URL("../../src/index.tsx", import.meta.url), "utf8");
  const body = src.slice(src.indexOf('if (kind === "learn_cmd") {'), src.indexOf('if (kind === "learned") {'));
  const { steamGameId } = await import("../../src/gameid.ts").catch(() => ({ steamGameId: undefined }));
  const opened: string[] = [], closed: string[] = [], known = new Set(["1999990", (3200000000n * 2n ** 32n + 2n ** 25n).toString()]);
  const SteamClient = { Apps: { RunGame: (id: string) => known.has(id) && opened.push(id), TerminateApp: (id: string) => known.has(id) && closed.push(id) } };
  const run = new Function("kind", "appid", "detail", "SteamClient", "steamGameId", body) as (...a: unknown[]) => void;
  return { cmd: (appid: number, what: string) => run("learn_cmd", appid, what, SteamClient, steamGameId), opened, closed };
}

await test("a shortcut's is its 64-bit id, a Steam game's its own", async () => {
  const { steamGameId } = await import("../../src/gameid.ts");
  eq(steamGameId(1999990), "1999990");
  eq(steamGameId(3805838733), "16345952892118630400"); // what Steam named F2's test shortcut to its own process
});

await test("the panel's own code opens both, and only what it was asked", async () => {
  const s = await steam();
  s.cmd(1999990, "run");
  s.cmd(1999990, "stop");
  eq(s.opened.join() + "|" + s.closed.join(), "1999990|1999990", "a Steam game");
  const sc = 3200000000; // its 64-bit id is the second one Steam knows here
  s.cmd(sc, "run");
  s.cmd(sc, "stop");
  eq(s.opened[1] ?? "nothing", (BigInt(sc) * 2n ** 32n + 2n ** 25n).toString(), "a shortcut is opened");
  eq(s.closed[1] ?? "nothing", s.opened[1], "and closed");
});

await test("two shortcuts, or a shortcut and a Steam game, never share an id", async () => {
  const { steamGameId } = await import("../../src/gameid.ts");
  const ids = [1, 440, 0x7fffffff, 0x80000000, 0x80000001, 3200000501, 0xffffffff].map(steamGameId);
  eq(new Set(ids).size, ids.length);
  for (const a of [0x80000000, 3200000501, 0xffffffff]) {
    eq(BigInt(steamGameId(a)) >> 32n, BigInt(a), "the backend reads it back the same (_env_appids)");
    eq(BigInt(steamGameId(a)) & 0xffffffffn, 0x02000000n);
  }
});

await test("what isn't an app id opens nothing", async () => {
  const { steamGameId } = await import("../../src/gameid.ts");
  for (const bad of [0, -1, 1.5, NaN, Infinity, 2 ** 32, 1e19, "440" as unknown as number, null as unknown as number]) {
    let threw = false;
    try {
      steamGameId(bad);
    } catch {
      threw = true;
    }
    eq(threw, true, String(bad));
  }
});

console.log(`\n${passed}/${passed + failed} passed`);
if (failed) process.exit(1);
