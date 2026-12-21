// The bench's own browser, started, tracked and stopped by this supervisor (V3 review, 21-Dec-2026).
//
//   node browser.mjs --profile <dir> --launch "<launcher words>" [--] <command…>   ("@PORT" in it becomes the port)
//
// The launcher (e.g. `google-chrome`, or `flatpak run --filesystem=/tmp com.google.Chrome`) starts in a session and
// process group of its own, with the profile and `--remote-debugging-port=0`; the port comes from DevToolsActivePort.
// While it runs, every process that belongs to it is tracked by PID and start time (so a reused PID is never taken for
// it): the launcher's descendants and the descendants of every tracked process, the members of its process group, and
// — where the process table gives exact arguments (Linux /proc) — processes of this user with the argument
// `--user-data-dir=<profile>` exactly, and their descendants. That last one is how Chrome's sandboxed processes under
// Flatpak are found: flatpak-portal starts them, outside the launcher's tree and session. Tracking starts before the
// launcher can exit, so a helper reparented to PID 1 later stays tracked.
//
// Stopping signals every tracked process (the launcher with them, never first), keeps tracking while they exit, ends
// with SIGKILL, and then verifies each tracked process is gone and a fresh scan finds none. Only then is the profile
// deleted and cleanup reported. If the process table cannot be read, or anything is left, it says so and exits 1.
// Nothing else is touched: other processes are never matched by partial paths or names.
//
// Before launching: the process table must be readable (else nothing starts), and the profile folder is created new
// and exclusively (an existing one is refused, never reused or deleted). If the table becomes unreadable while it
// runs, the run's own instance is still stopped — its process group and the launcher's handle — but cleanup is never
// reported as verified.
import { spawn } from "node:child_process";
import { readFileSync, readdirSync, existsSync, rmSync, mkdirSync } from "node:fs";
// tests: a root that does not exist behaves as a system without /proc (macOS); a time after which nothing can be listed
const PROC = process.env.MODALDOC_PROC_ROOT || "/proc";
const BLIND_AT = process.env.MODALDOC_BLIND_AFTER_MS ? Date.now() + +process.env.MODALDOC_BLIND_AFTER_MS : Infinity;
import { execFileSync } from "node:child_process";

const sleep = (ms) => new Promise((r) => setTimeout(r, ms));

/** The process table: pid → { ppid, pgid, start, args (exact, or null where not available) } */
export const hasProc = () => existsSync(`${PROC}/self/stat`);
export function table(source = process.env.MODALDOC_PROCSRC || (hasProc() ? "proc" : "ps")) {
  if (source === "none" || Date.now() >= BLIND_AT) return null; // tests: a system where nothing can be listed
  const rows = new Map();
  if (source === "proc") {
    let uid = null;
    try { uid = process.getuid(); } catch {}
    let ids;
    try { ids = readdirSync(PROC); } catch { return null; } // no /proc here: nothing listed, nothing claimed
    for (const d of ids) {
      if (!/^\d+$/.test(d)) continue;
      try {
        const st = readFileSync(`${PROC}/${d}/stat`, "utf8");
        const f = st.slice(st.lastIndexOf(")") + 2).split(" "); // after "pid (comm) "
        const status = readFileSync(`${PROC}/${d}/status`, "utf8");
        const own = uid == null || new RegExp(`^Uid:\\s+${uid}\\s`, "m").test(status);
        const args = readFileSync(`${PROC}/${d}/cmdline`, "utf8").split("\0").filter((x, i, a) => i < a.length - 1 || x);
        rows.set(+d, { ppid: +f[1], pgid: +f[2], start: f[19], args: own ? args : null });
      } catch { /* gone meanwhile */ }
    }
    return rows.size ? rows : null;
  }
  try {
    const out = execFileSync("ps", ["-A", "-o", "pid=", "-o", "ppid=", "-o", "pgid=", "-o", "lstart="], { encoding: "utf8" });
    for (const l of out.split("\n")) {
      const m = l.trim().match(/^(\d+)\s+(\d+)\s+(\d+)\s+(.+)$/);
      if (m) rows.set(+m[1], { ppid: +m[2], pgid: +m[3], start: m[4].trim(), args: null });
    }
    return rows.size ? rows : null;
  } catch { return null; }
}

export class Tracker {
  constructor(profile, source) { this.profile = profile; this.source = source; this.known = new Map(); this.root = null; this.pgid = null; this.blind = false; }
  /** Add every process that belongs to the run; returns the table read, or null */
  scan() {
    const t = table(this.source);
    if (!t) { this.blind = true; return null; }
    const flag = `--user-data-dir=${this.profile}`;
    const add = (pid) => { const r = t.get(pid); if (r && !this.known.has(pid)) this.known.set(pid, r.start); };
    if (this.root != null) add(this.root);
    for (const [pid, r] of t) {
      if (this.pgid != null && r.pgid === this.pgid) add(pid);
      if (r.args && r.args.includes(flag)) add(pid); // the exact argument, never a substring
    }
    // descendants of everything tracked and still alive with the same start time
    for (let grew = true; grew;) {
      grew = false;
      for (const [pid, r] of t) {
        if (this.known.has(pid)) continue;
        const p = t.get(r.ppid);
        if (p && this.known.get(r.ppid) === p.start) { this.known.set(pid, r.start); grew = true; }
      }
    }
    return t;
  }
  /** Tracked processes still alive (same PID and start time) */
  alive(t = table(this.source)) {
    if (!t) return null;
    return [...this.known].filter(([pid, start]) => t.get(pid)?.start === start).map(([pid]) => pid);
  }
}

/** Start the launcher in its own session and group; returns { child, tracker } */
export function launch(words, profile, { source } = {}) {
  const [cmd, ...args] = words;
  const child = spawn(cmd, args, { detached: true, stdio: "ignore" });
  child.on("error", (e) => { child.failed = e; });
  const tracker = new Tracker(profile, source);
  tracker.child = child;
  tracker.root = child.pid;
  tracker.pgid = child.pid; // detached: the child leads a new session and group
  tracker.scan();
  return { child, tracker };
}

/** Stop everything tracked and verify it; { verified, tracked, left, blind } */
export async function stop(tracker, { termMs = 4000, killMs = 3000 } = {}) {
  tracker.scan();
  if (tracker.blind) return blindStop(tracker, termMs, killMs);
  const signal = (sig) => {
    const t = table(tracker.source);
    for (const pid of tracker.alive(t) || []) { try { process.kill(pid, sig); } catch {} }
  };
  for (const [sig, ms] of [["SIGTERM", termMs], ["SIGKILL", killMs]]) {
    signal(sig);
    for (let waited = 0; waited < ms; waited += 100) {
      await sleep(100);
      tracker.scan(); // children started while stopping are tracked too
      const a = tracker.alive();
      if (a && !a.length) break;
      if (a) signal(sig);
    }
  }
  await sleep(150);
  tracker.scan();
  if (tracker.blind) return blindStop(tracker, termMs, killMs);
  const left = tracker.alive();
  const verified = !tracker.blind && left != null && left.length === 0;
  return { verified, tracked: tracker.known.size, left: left || [], blind: tracker.blind };
}

/** Processes can no longer be listed: stop the run's own instance anyway, by what is certainly ours — its process group
 * (the launcher leads it; a group id is not reused while members are left) and the launcher's own handle — and never
 * report it verified. Tracked PIDs are not signalled: without the table their start time cannot be checked. */
async function blindStop(tracker, termMs, killMs) {
  tracker.blind = true;
  const ch = tracker.child;
  const groupAlive = () => { try { process.kill(-tracker.pgid, 0); return true; } catch (e) { return e.code === "EPERM"; } };
  for (const [sig, ms] of [["SIGTERM", termMs], ["SIGKILL", killMs]]) {
    if (tracker.pgid != null) { try { process.kill(-tracker.pgid, sig); } catch {} }
    if (ch && ch.exitCode == null && ch.signalCode == null) { try { ch.kill(sig); } catch {} }
    for (let waited = 0; waited < ms && groupAlive(); waited += 100) await sleep(100);
  }
  return { verified: false, tracked: tracker.known.size, left: [], blind: true };
}

async function main() {
  const argv = process.argv.slice(2);
  const opt = (k) => { const i = argv.indexOf(k); return i >= 0 ? argv.splice(i, 2)[1] : null; };
  const profile = opt("--profile"), launcher = opt("--launch"), portWait = +(opt("--wait-ms") || 30000);
  if (argv[0] === "--") argv.shift();
  if (!profile || !launcher || !argv.length) { console.error("usage: browser.mjs --profile <dir> --launch <words> -- <command…>"); process.exit(2); }
  // the process table first: if it cannot be read, nothing is started
  if (!table()) { console.error("modaldoc: cannot list processes here: the browser is not started (cleanup could not be verified)"); process.exit(1); }
  // a new folder, created exclusively: an existing one (a real profile, anyone's files) is never used nor deleted
  try { mkdirSync(profile); } catch (e) { console.error(`modaldoc: the profile folder must be new (${e.code}): ${profile}`); process.exit(2); }
  const words = launcher.split(/\s+/).filter(Boolean).concat(["--headless=new", "--disable-gpu", "--hide-scrollbars",
    "--no-first-run", "--no-default-browser-check", "--allow-file-access-from-files", "--remote-debugging-port=0",
    `--user-data-dir=${profile}`, "about:blank"]);
  const { child, tracker } = launch(words, profile);
  const poll = setInterval(() => tracker.scan(), 200);
  let rc = 0, stopping = null;
  const finish = async (code) => {
    if (stopping) return stopping;
    stopping = (async () => {
      clearInterval(poll);
      const r = await stop(tracker);
      if (r.verified) {
        rmSync(profile, { recursive: true, force: true });
        console.error(`modaldoc: browser stopped and verified (${r.tracked} processes tracked, none left)`);
      } else if (r.blind) {
        console.error("modaldoc: processes could not be listed while stopping: its own process group was stopped, but cleanup is NOT verified; profile kept at " + profile);
      } else {
        console.error(`modaldoc: browser processes still running: ${r.left.join(" ")}; profile kept at ${profile}`);
      }
      process.exit(code || (r.verified ? 0 : 1));
    })();
    return stopping;
  };
  for (const s of ["SIGINT", "SIGTERM", "SIGHUP"]) process.on(s, () => finish(130));
  try {
    let port = null;
    for (let t = 0; t < portWait && !port && !child.failed; t += 200) {
      try { port = readFileSync(`${profile}/DevToolsActivePort`, "utf8").split("\n")[0].trim(); } catch {}
      if (port) { try { await fetch(`http://127.0.0.1:${port}/json/version`); } catch { port = null; } }
      if (!port) await sleep(200);
    }
    if (!port) { console.error(`modaldoc: the browser did not start${child.failed ? ` (${child.failed.code || child.failed.message})` : ""}`); rc = 1; }
    else {
      const run = spawn(argv[0], argv.slice(1).map((a) => a.replace("@PORT", port)), { stdio: "inherit" });
      rc = await new Promise((r) => {
        run.on("error", (e) => { console.error(`modaldoc: cannot run ${argv[0]}: ${e.code || e.message}`); r(1); });
        run.on("exit", (c, s) => r(c ?? (s ? 1 : 0)));
      });
    }
  } catch (e) { console.error("modaldoc:", e.message); rc = 1; }
  await finish(rc);
}
if (import.meta.url === `file://${process.argv[1]}`) main();
