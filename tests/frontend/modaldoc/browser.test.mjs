// browser.mjs without a browser: fake launchers whose helpers do not name the profile, escape to their own session or
// get reparented to PID 1, ignore SIGTERM, or are started outside the tree with the exact profile argument (Flatpak's
// portal); someone else's processes that must survive (an unrelated one, ones naming a similar path); and the CLI's
// refusals and failures. Run once as is and once as a system without /proc (MODALDOC_PROC_ROOT on a missing folder,
// which is what macOS is). Every process a case starts is stopped in `finally`, by PIDs the fake processes write
// themselves — never by reading /proc.
// Usage: node tests/frontend/modaldoc/browser.test.mjs
import { spawn, spawnSync } from "node:child_process";
import { mkdtempSync, mkdirSync, writeFileSync, readFileSync, existsSync, rmSync } from "node:fs";
import { tmpdir } from "node:os";

const HERE = new URL(".", import.meta.url).pathname;
const NOPROC = process.env.MODALDOC_PROC_ROOT && !existsSync(`${process.env.MODALDOC_PROC_ROOT}/self/stat`);
if (!process.env.MODALDOC_TEST_CHILD) {
  // the parent: this file as is, then as a system without /proc (a fresh process: browser.mjs reads it at load)
  const runs = [{}, { MODALDOC_PROC_ROOT: `${tmpdir()}/modaldoc-no-proc-${process.pid}` }];
  let rc = 0;
  for (const env of runs) {
    const r = spawnSync(process.execPath, [new URL(import.meta.url).pathname], { env: { ...process.env, ...env, MODALDOC_TEST_CHILD: "1" }, stdio: "inherit" });
    rc ||= r.status ?? 1;
  }
  process.exit(rc);
}
const { launch, stop, table, hasProc } = await import("./browser.mjs");

const sleep = (ms) => new Promise((r) => setTimeout(r, ms));
const alive = (pid) => { try { process.kill(pid, 0); return true; } catch (e) { return e.code === "EPERM"; } };
let fails = 0, n = 0;
const label = hasProc() ? "with /proc" : "without /proc";
const ok = (c, name) => { n++; if (!c) fails++; console.log(`${c ? "ok  " : "FAIL"} [${label}] ${name}`); };
const waitFor = async (f, ms = 4000) => { for (let t = 0; t < ms; t += 50) { if (f()) return true; await sleep(50); } return f(); };
const readPids = (f) => existsSync(f) ? readFileSync(f, "utf8").split("\n").filter(Boolean).map((l) => l.split(" ")).map(([k, v]) => [k, +v]) : [];
const kill9 = (pids) => { for (const p of pids) { if (p > 1) { try { process.kill(p, "SIGKILL"); } catch {} } } };
const started = []; // everything a case started that has its own group: [pid]
const other = (cmd, args) => { const c = spawn(cmd, args, { detached: true, stdio: "ignore" }); c.unref(); started.push(c.pid); return c.pid; };

// A launcher (sh) that starts the kinds of helpers seen under Flatpak, none naming the profile, and writes their PIDs.
const LAUNCHER = `
out="$1"
echo "launcher $$" >> "$out"
sleep 30 & echo "plain $!" >> "$out"                                   # a helper without the profile path
sh -c 'trap "" TERM; while :; do sleep 1; done' & echo "noterm $!" >> "$out"   # ignores SIGTERM
(sleep 31 & echo "orphan $!" >> "$out") &                              # its parent exits at once: reparented to PID 1
node -e 'const c=require("child_process").spawn("sleep",["32"],{detached:true,stdio:"ignore"}); require("fs").appendFileSync(process.argv[1],"session "+c.pid+"\\n"); c.unref(); setInterval(()=>{},1000)' "$out" &
echo "sessionparent $!" >> "$out"                                     # a child in a session of its own, under a parent
wait
`;

async function scenario(source) {
  const dir = mkdtempSync(`${tmpdir()}/mdb-`);
  const prof = `${dir}/prof`, pids = `${dir}/pids`;
  let got = [];
  try {
    writeFileSync(`${dir}/launcher.sh`, LAUNCHER);
    const ctl = [other("sleep", ["60"]), other("sh", ["-c", "sleep 61", "x", `--user-data-dir=${prof}2`]),
      other("sh", ["-c", "sleep 62", "x", `--data=${prof}/inside`])];
    const { child, tracker } = launch(["sh", `${dir}/launcher.sh`, pids], prof, { source });
    started.push(child.pid);
    const portal = source === "proc" ? other("sh", ["-c", "sleep 63 & wait", "x", `--user-data-dir=${prof}`]) : null;
    await waitFor(() => readPids(pids).length >= 6);
    for (let i = 0; i < 4; i++) { tracker.scan(); await sleep(100); }
    got = readPids(pids);
    ok(got.length >= 6 && got.every(([, p]) => alive(p)), `${source}: the launcher and its helpers are running`);
    const r = await stop(tracker, { termMs: 1500, killMs: 1500 });
    ok(r.verified && r.left.length === 0, `${source}: stopped and verified (${r.tracked} tracked)`);
    for (const [k, pid] of got) ok(!alive(pid), `${source}: "${k}" is gone`);
    if (portal) ok(!alive(portal), `${source}: the process with the exact profile argument outside the tree is gone`);
    ok(ctl.every(alive), `${source}: someone else's processes (unrelated, similar paths) are untouched`);
  } finally {
    kill9(got.map(([, p]) => p));
    rmSync(dir, { recursive: true, force: true });
  }
}

// the first review's case: a launcher that starts "sleep 4 &" and waits
async function reviewCase(source) {
  const dir = mkdtempSync(`${tmpdir()}/mdb-`);
  let got = [];
  try {
    const { child, tracker } = launch(["sh", "-c", `echo "launcher $$" >> "$0"; sleep 4 & echo "sleep $!" >> "$0"; wait`, `${dir}/pids`], `${dir}/prof`, { source });
    started.push(child.pid);
    await waitFor(() => readPids(`${dir}/pids`).length >= 2);
    tracker.scan();
    got = readPids(`${dir}/pids`);
    const r = await stop(tracker, { termMs: 1500, killMs: 1500 });
    ok(got.length === 2 && got.every(([, p]) => !alive(p)) && r.verified, `${source}: review case — the launcher and its sleep are gone, verified`);
  } finally {
    kill9(got.map(([, p]) => p));
    rmSync(dir, { recursive: true, force: true });
  }
}

// The CLI with a fake browser that writes its own PID and its helper's (no /proc needed to find them).
async function cli() {
  const dir = mkdtempSync(`${tmpdir()}/mdb-`);
  const fake = `${dir}/fakechrome.mjs`;
  const all = [];
  try {
    writeFileSync(fake, `
import http from "node:http"; import { writeFileSync, appendFileSync } from "node:fs"; import { spawn } from "node:child_process";
appendFileSync(process.env.PIDS, "browser " + process.pid + "\\n");
const prof = process.argv.find((a) => a.startsWith("--user-data-dir=")).slice(16);
const s = http.createServer((q, r) => r.end("{}")).listen(0, "127.0.0.1", () => {
  const h = spawn("sleep", ["40"], { stdio: "ignore" }); appendFileSync(process.env.PIDS, "helper " + h.pid + "\\n");
  writeFileSync(prof + "/DevToolsActivePort", s.address().port + "\\n/devtools/browser/x\\n");
});`);
    const run = (env, cmd, prof = `${dir}/prof-${Math.random().toString(36).slice(2)}`) => {
      const pidsFile = `${dir}/pids-${Math.random().toString(36).slice(2)}`;
      const r = spawnSync(process.execPath, [`${HERE}browser.mjs`, "--profile", prof, "--launch", `${process.execPath} ${fake}`, "--", ...cmd],
        { env: { ...process.env, ...env, PIDS: pidsFile }, encoding: "utf8", timeout: 60000 });
      const pids = readPids(pidsFile).map(([, p]) => p);
      all.push(...pids);
      return { ...r, prof, pids };
    };
    const exit = (c) => [process.execPath, "-e", `process.exit(${c})`, "@PORT"];

    const a = run({}, exit(3));
    ok(a.status === 3, `cli: the command's failure is the run's (${a.status})`);
    ok(a.pids.length === 2 && a.pids.every((p) => !alive(p)), "cli: after a failure the browser and its helper are gone");
    ok(/stopped and verified/.test(a.stderr) && !existsSync(a.prof), "cli: verified, and only then the profile deleted");

    const b = run({}, exit(0));
    ok(b.status === 0 && b.pids.length === 2 && b.pids.every((p) => !alive(p)) && !existsSync(b.prof), "cli: success: browser and helper gone, profile deleted");

    const c = run({}, ["/nonexistent/modaldoc-command", "@PORT"]);
    ok(c.status === 1 && /cannot run/.test(c.stderr) && c.pids.length === 2 && c.pids.every((p) => !alive(p)) && /stopped and verified/.test(c.stderr), "cli: a command that cannot start (ENOENT) still stops the browser, verified");

    const d = run({ MODALDOC_PROCSRC: "none" }, exit(0));
    ok(d.status === 1 && /not started/.test(d.stderr) && !/verified \(/.test(d.stderr) && d.pids.length === 0 && !existsSync(d.prof), "cli: processes cannot be listed before launching — nothing starts, nothing claimed");

    const e = run({ MODALDOC_BLIND_AFTER_MS: "1500" }, [process.execPath, "-e", "setTimeout(()=>{},2500)", "@PORT"]);
    ok(e.status === 1 && /NOT verified/.test(e.stderr) && !/stopped and verified/.test(e.stderr) && existsSync(e.prof), "cli: listing lost while running — fails, claims nothing, keeps the profile");
    ok(e.pids.length === 2 && e.pids.every((p) => !alive(p)), "cli: …and its own browser and helper are stopped anyway");

    const sentinelDir = `${dir}/existing`;
    mkdirSync(sentinelDir); writeFileSync(`${sentinelDir}/sentinel`, "keep me");
    const f = run({}, exit(0), sentinelDir);
    ok(f.status === 2 && /must be new/.test(f.stderr) && f.pids.length === 0 && readFileSync(`${sentinelDir}/sentinel`, "utf8") === "keep me", "cli: an existing --profile is refused, the browser not started, its files kept");
  } finally {
    kill9(all);
    rmSync(dir, { recursive: true, force: true });
  }
}

try {
  ok(hasProc() === !NOPROC, `this run ${NOPROC ? "has no /proc" : "reads /proc"} as intended`);
  ok(NOPROC ? table("proc") === null : table("proc") != null, "reading /proc never throws (null where there is none)");
  const sources = hasProc() ? ["proc", "ps"] : ["ps"];
  for (const s of sources) { await scenario(s); await reviewCase(s); }
  await cli();
} finally {
  kill9(started);
}
console.log(`\n[${label}] ${n - fails}/${n} passed`);
process.exit(fails ? 1 : 0);
