// browser.mjs without a browser: fake launchers whose helpers do not name the profile, escape to their own session or
// get reparented to PID 1, ignore SIGTERM, or are started outside the tree with the exact profile argument (Flatpak's
// portal); and processes of someone else's run that must survive (an unrelated one, and ones naming a similar path).
// Usage: node tests/frontend/modaldoc/browser.test.mjs
import { spawn, spawnSync } from "node:child_process";
import { mkdtempSync, writeFileSync, readFileSync, existsSync, rmSync } from "node:fs";
import { tmpdir } from "node:os";
import { launch, stop, table } from "./browser.mjs";

const HERE = new URL(".", import.meta.url).pathname;
const sleep = (ms) => new Promise((r) => setTimeout(r, ms));
const alive = (pid) => { try { process.kill(pid, 0); return true; } catch (e) { return e.code === "EPERM"; } };
let fails = 0, n = 0;
const ok = (c, name) => { n++; if (!c) fails++; console.log(`${c ? "ok  " : "FAIL"} ${name}`); };
const waitFor = async (f, ms = 3000) => { for (let t = 0; t < ms; t += 50) { if (f()) return true; await sleep(50); } return f(); };
const others = [];
const other = (cmd, args) => { const c = spawn(cmd, args, { detached: true, stdio: "ignore" }); c.unref(); others.push(c.pid); return c.pid; };

// A launcher (sh) that starts the kinds of helpers seen under Flatpak, none naming the profile, then waits like one.
const LAUNCHER = `
out="$1"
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
  writeFileSync(`${dir}/launcher.sh`, LAUNCHER);
  // someone else's: unrelated, and with similar paths (a prefix, a path inside) — never the exact profile argument
  const ctl = [other("sleep", ["60"]), other("sh", ["-c", "sleep 61", "x", `--user-data-dir=${prof}2`]),
    other("sh", ["-c", "sleep 62", "x", `--data=${prof}/inside`])];
  const { child, tracker } = launch(["sh", `${dir}/launcher.sh`, pids], prof, { source });
  // Flatpak's portal: started outside the launcher's tree and session, with the exact profile argument (Linux only)
  const portal = source === "proc" ? other("sh", ["-c", "sleep 63 & wait", "x", `--user-data-dir=${prof}`]) : null;
  await waitFor(() => existsSync(pids) && readFileSync(pids, "utf8").split("\n").filter(Boolean).length >= 5);
  for (let i = 0; i < 4; i++) { tracker.scan(); await sleep(100); } // what the supervisor's poll does
  const got = Object.fromEntries(readFileSync(pids, "utf8").split("\n").filter(Boolean).map((l) => l.split(" ")).map(([k, v]) => [k, +v]));
  ok(Object.values(got).every(alive) && alive(child.pid), `${source}: the launcher and its helpers are running`);
  const t = table(source);
  const op = t.get(got.orphan)?.ppid;
  ok(op != null && op !== child.pid && !Object.values(got).includes(op), `${source}: one helper was reparented away from the launcher (ppid ${op})`);
  const r = await stop(tracker, { termMs: 1500, killMs: 1500 });
  ok(r.verified && r.left.length === 0, `${source}: stopped and verified (${r.tracked} tracked)`);
  ok(!alive(child.pid), `${source}: the launcher is gone`);
  for (const [k, pid] of Object.entries(got)) ok(!alive(pid), `${source}: helper "${k}" is gone`);
  if (portal) ok(!alive(portal), `${source}: the process with the exact profile argument outside the tree is gone`);
  ok(ctl.every(alive), `${source}: someone else's processes (unrelated, similar paths) are untouched`);
  ctl.forEach((p) => { try { process.kill(p, "SIGKILL"); } catch {} });
  rmSync(dir, { recursive: true, force: true });
}

// the review's case: a launcher that starts "sleep 4 &" and waits; its helper is reparented to PID 1 once it is killed
async function reviewCase(source) {
  const { child, tracker } = launch(["sh", "-c", "sleep 4 & echo $! > /dev/null; wait"], "/nonexistent-profile", { source });
  await sleep(300);
  tracker.scan();
  const helper = [...tracker.known.keys()].find((p) => p !== child.pid);
  const r = await stop(tracker, { termMs: 1500, killMs: 1500 });
  ok(helper && !alive(helper) && r.verified, `${source}: review case — the launcher's sleep is tracked and gone, verified`);
}

// the CLI: the command fails, cleanup still runs and is verified; and with no process table nothing is claimed
async function cli() {
  const dir = mkdtempSync(`${tmpdir()}/mdb-`);
  const fake = `${dir}/fakechrome.mjs`;
  writeFileSync(fake, `
import http from "node:http"; import { writeFileSync, appendFileSync } from "node:fs"; import { spawn } from "node:child_process";
const prof = process.argv.find((a) => a.startsWith("--user-data-dir=")).slice(16);
const s = http.createServer((q, r) => r.end("{}")).listen(0, "127.0.0.1", () => {
  const h = spawn("sleep", ["40"], { stdio: "ignore" }); appendFileSync(process.env.PIDS, h.pid + "\\n");
  writeFileSync(prof + "/DevToolsActivePort", s.address().port + "\\n/devtools/browser/x\\n");
});`);
  const run = (env, cmd) => {
    const pidsFile = `${dir}/pids-${Math.random().toString(36).slice(2)}`;
    const prof = `${dir}/prof-${Math.random().toString(36).slice(2)}`;
    const r = spawnSync("node", [`${HERE}browser.mjs`, "--profile", prof, "--launch", `node ${fake}`, "--", ...cmd],
      { env: { ...process.env, ...env, PIDS: pidsFile }, encoding: "utf8", timeout: 60000 });
    const helpers = existsSync(pidsFile) ? readFileSync(pidsFile, "utf8").split("\n").filter(Boolean).map(Number) : [];
    return { ...r, prof, helpers };
  };
  const a = run({}, ["node", "-e", "process.exit(3)", "@PORT"]);
  ok(a.status === 3, `cli: the command's failure is the run's (${a.status})`);
  ok(a.helpers.length === 1 && a.helpers.every((p) => !alive(p)), "cli: after a failure the browser's helper is gone");
  ok(/stopped and verified/.test(a.stderr) && !existsSync(a.prof), "cli: verified, and only then the profile deleted");
  const b = run({}, ["node", "-e", "process.exit(0)", "@PORT"]);
  ok(b.status === 0 && b.helpers.every((p) => !alive(p)) && !existsSync(b.prof), "cli: success: helper gone, profile deleted");
  const c = run({ MODALDOC_PROCSRC: "none" }, ["node", "-e", "process.exit(0)", "@PORT"]);
  ok(c.status === 1 && /NOT verified/.test(c.stderr) && !/stopped and verified/.test(c.stderr) && existsSync(c.prof), "cli: no process table — fails, claims nothing, keeps the profile");
  // that run could not stop its browser: clean it up here, by its own group (the launcher led it) and its helper
  for (const p of c.helpers) { try { process.kill(p, "SIGKILL"); } catch {} }
  const t = table("proc") || table("ps");
  for (const [pid, r] of t || []) if (r.args && r.args.includes(`--user-data-dir=${c.prof}`)) { try { process.kill(-r.pgid, "SIGKILL"); } catch {} }
  rmSync(dir, { recursive: true, force: true });
}

const sources = existsSync("/proc/self/stat") ? ["proc", "ps"] : ["ps"];
for (const s of sources) { await scenario(s); await reviewCase(s); }
await cli();
others.forEach((p) => { try { process.kill(p, "SIGKILL"); } catch {} });
console.log(`\n${n - fails}/${n} passed`);
process.exit(fails ? 1 : 0);
