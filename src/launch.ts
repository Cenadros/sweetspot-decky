// Launch options merging: adds ours without touching what the user or other plugins put there
// (e.g. Panel de Control with OptiScaler/FSR4). Steam format: [VAR=value…] [wrappers…] %command% [args…]

const CMD = "%command%";
const ENV = /^[A-Za-z_][A-Za-z0-9_]*=/;

interface Parsed {
  env: [string, string][];
  wrappers: string[];
  args: string[];
}

function tokenize(s: string): string[] {
  const out: string[] = [];
  let cur = "";
  let q: string | null = null;
  let has = false;
  for (const ch of s) {
    if (q) {
      cur += ch;
      if (ch === q) q = null;
    } else if (ch === '"' || ch === "'") {
      q = ch;
      cur += ch;
      has = true;
    } else if (/\s/.test(ch)) {
      if (has) out.push(cur);
      cur = "";
      has = false;
    } else {
      cur += ch;
      has = true;
    }
  }
  if (has) out.push(cur);
  return out;
}

export function parse(s: string): Parsed {
  const t = tokenize(s ?? "");
  const i = t.indexOf(CMD);
  const pre = i >= 0 ? t.slice(0, i) : [];
  const args = i >= 0 ? t.slice(i + 1) : t; // without %command%, Steam appends them as arguments
  const env: [string, string][] = [];
  const wrappers: string[] = [];
  let inEnv = true;
  for (const tok of pre) {
    if (inEnv && ENV.test(tok)) {
      const k = tok.slice(0, tok.indexOf("="));
      env.push([k, tok.slice(k.length + 1)]);
    } else {
      inEnv = false;
      wrappers.push(tok);
    }
  }
  return { env, wrappers, args };
}

export function serialize(p: Parsed): string {
  const pre = [...p.env.map(([k, v]) => `${k}=${v}`), ...p.wrappers];
  if (!pre.length && !p.args.length) return "";
  return [...pre, CMD, ...p.args].join(" ");
}

const unq = (v: string) => v.replace(/^(["'])(.*)\1$/, "$2");

// What goes together is looked at, removed and put back whole, never word by word: "-h 1080" isn't "-w 1080", and a "1080" of the player's isn't ours.
type Unit = string[];
const same = (a: Unit, b: Unit) => a.length === b.length && a.every((x, i) => unq(x) === unq(b[i]));
const has = (l: Unit[], u: Unit) => l.some((x) => same(x, u));
const count = (l: Unit[], u: Unit) => l.filter((x) => same(x, u)).length;
const program = (u: Unit) => unq(u[0]);
const key = (u: Unit) => (isOption(u[0]) ? unq(u[0]).split("=")[0] : ""); // (what comes before any option is all one thing)
const isOption = (x: string) => /^[+-]/.test(x) && !/^[+-]\.?\d/.test(x); // (a negative number is a value)

/** The game's arguments: each option with what follows it up to the next one, and first of all what comes before any option, whole: which goes with which can't be known */
function options(args: string[]): Unit[] {
  const out: Unit[] = [];
  for (const x of args) if (isOption(x) || !out.length) out.push([x]); else out[out.length - 1].push(x);
  return out;
}

/** What goes before %command%: each program, with the numbers and variables given to it, and its options up to "--" if it has any (or to the end: where they finish can't be known) */
function programs(wrappers: string[]): Unit[] {
  const out: Unit[] = [];
  for (const x of wrappers) if (isOpen(out[out.length - 1]) || (out.length && (isOption(x) || /^\d|=/.test(x)))) out[out.length - 1].push(x); else out.push([x]);
  return out;
}
const isOpen = (u?: Unit) => !!u && u.some((x, i) => i > 0 && isOption(x)) && u[u.length - 1] !== "--";

// WINEDLLOVERRIDES goes DLL by DLL: "a,b=n" is a=n and b=n
const DLL = "WINEDLLOVERRIDES";
const entries = (v: string) => unq(v).split(";").map((x) => x.trim()).filter(Boolean);
const halves = (e: string): [string, string] => (e.includes("=") ? [e.slice(0, e.indexOf("=")), e.slice(e.indexOf("="))] : [e, ""]);
const plain = (n: string) => n.trim().toLowerCase().replace(/\.dll$/, "");
const names = (e: string) => halves(e)[0].split(",").map(plain);
const pairs = (e: string) => names(e).map((n) => n + (halves(e)[1].toLowerCase().replace(/\s/g, "") || "="));
const quoted = (was: string, l: string[]) => { const q = was[0] === "'" ? "'" : '"'; return q + l.join(";") + q; };
/** That entry, only with the DLLs that nobody has set in `l`; null: they all are */
function unset(l: string[], e: string): string | null {
  const set = new Set(l.flatMap(names)), left = halves(e)[0].split(",").filter((n) => !set.has(plain(n)));
  return left.length ? left.join(",") + halves(e)[1] : null;
}
const lastDll = (env: [string, string][]) => env.map(([k]) => k).lastIndexOf(DLL); // (the last one is the one that counts)
const dllPairs = (l: Parsed[]) => new Set(l.flatMap((x) => x.env.filter(([k]) => k === DLL).flatMap(([, v]) => entries(v).flatMap(pairs))));

/** Removes from `current` whatever we recognize as ours (any known recommendation for this game), but what's in `spare`. Ours is only added when it
 * isn't there, so what's there more times than we'd put it isn't (only) ours, and stays. */
export function strip(current: string, known: string[], protect: string[] = [], spare: string[] = []): Parsed {
  const p = parse(current), k = known.map(parse), s = spare.map(parse), prot = new Set(protect.flatMap((x) => [x, unq(x), ...(ENV.test(x) ? [] : tokenize(x))]));
  const left = (l: Unit[], of: (x: Parsed) => Unit[]) => {
    const ours = (u: Unit) => Math.max(0, ...k.map((x) => count(of(x), u))), keep = s.flatMap(of);
    return l.filter((u) => u.some((x, i) => (i === 0 || (isOption(x) && x !== "--")) && (prot.has(x) || prot.has(unq(x)))) || has(keep, u) || count(l, u) > ours(u));
  };
  const protEnv = protect.filter((x) => ENV.test(x)).map((x): [string, string] => [x.slice(0, x.indexOf("=")), x.slice(x.indexOf("=") + 1)]); // (each by itself: they come in any order)
  const kDll = dllPairs(k), keepDll = new Set([...dllPairs(s), ...dllPairs([{ env: protEnv, wrappers: [], args: [] }])]);
  const inEnv = (l: [string, string][], [a, b]: [string, string]) => l.some(([x, y]) => x === a && unq(y) === unq(b));
  const vars = (l: Parsed[]) => l.flatMap((x) => x.env);
  const last = lastDll(p.env), several = p.env.filter(([a]) => a === DLL).length > 1; // (ours only goes in the last one; taken away, another would count)
  const env = p.env.flatMap(([a, b], i): [string, string][] => {
    if (inEnv(protEnv, [a, b])) return [[a, b]];
    if (a !== DLL) return inEnv(vars(s), [a, b]) || !inEnv(vars(k), [a, b]) || p.env.filter((x) => inEnv([x], [a, b])).length > 1 ? [[a, b]] : [];
    if (i !== last) return [[a, b]];
    const l = entries(b), all = l.flatMap(names);
    const stay = l.filter((e) => pairs(e).some((x) => !kDll.has(x) || keepDll.has(x)) || names(e).some((n) => all.filter((x) => x === n).length > 1));
    return stay.length === l.length ? [[a, b]] : stay.length || several ? [[a, quoted(b, stay)]] : [];
  });
  return { env, wrappers: left(programs(p.wrappers), (x) => programs(x.wrappers)).flat(), args: left(options(p.args), (x) => options(x.args)).flat() };
}

export interface MergeResult {
  value: string;
  kept: string[]; // foreign options that are kept
  conflicts: string[]; // ours that aren't set because they already have another value, or because there's no telling where they'd go
  unreadable?: true; // what's there, or ours, can't be read for sure: nothing's added, whatever it looks like
}

/** Something only a shell can read: another command, wherever it's stuck to, a redirection, a comment, another line, %command% twice or inside a text, a quote
 * that isn't closed, what's run, escaped or worked out. Nothing can be added there safely, nor taken away. In quotes, what separates commands is only text. */
const unreadable = (s: string) => {
  const t = tokenize(s);
  return /`|\$\(|\\[\s;"'\\]/.test(s) || separates(s) || t.some((x) => (x !== CMD && x.includes(CMD)) || /^[!{}]$/.test(x)) || t.filter((x) => x === CMD).length > 1 || tokenize(s + " x").length === t.length;
};
function separates(s: string): boolean {
  let q = "";
  for (let i = 0; i < s.length; i++) {
    const c = s[i];
    if (q !== "'" && c === "$" && s[i + 1] === "{" && !/^\$\{\w+\}/.test(s.slice(i))) return true;
    if (q) q = c === q ? "" : q;
    else if (c === '"' || c === "'") q = c;
    else if (/[;&|<>()]/.test(c) || (/\s/.test(c) && c !== " " && c !== "\t") || (c === "#" && !/\S/.test(s[i - 1] ?? "")) || (c === "\\" && !/[\w.-]/.test(s[i + 1] ?? ""))) return true;
  }
  return false;
}

export function merge(current: string, ours: string, known: string[], protect: string[] = []): MergeResult {
  const o = parse(ours), oArgs = options(o.args), oWraps = programs(o.wrappers);
  const conflicts: string[] = [];
  if (unreadable(current ?? "") || unreadable(ours)) return { value: current, kept: [current], unreadable: true, conflicts: [...o.env.map(([k]) => k), ...oWraps.map(program), ...oArgs.map((u) => key(u) || u.join(" "))] };
  const base = strip(current, known, protect, [ours]); // (what's there already of these stays where it is)
  const wraps = programs(base.wrappers), args = options(base.args), oDll = dllPairs([o]);
  const kept = [
    ...base.env.filter(([k, v]) => (k === DLL ? entries(v).flatMap(pairs).some((x) => !oDll.has(x)) : !o.env.some(([a, b]) => a === k && unq(b) === unq(v)))).map(([k, v]) => `${k}=${v}`),
    ...wraps.filter((u) => !has(oWraps, u)).map((u) => u.join(" ")), ...args.filter((u) => !has(oArgs, u)).map((u) => u.join(" "))];
  const env = [...base.env];
  let added = false;
  for (const [k, v] of o.env) {
    const i = env.map(([a]) => a).lastIndexOf(k);
    if (i < 0) env.push([k, v]), (added = true);
    else if (k === DLL) {
      const l = entries(env[i][1]), add = entries(v).map((e) => unset(l, e)).filter((e): e is string => e !== null);
      if (add.length) env[i] = [k, quoted(env[i][1], [...l, ...add])], (added = true);
      if (!setsDlls(env[i][1], v)) conflicts.push(k);
    } else if (unq(env[i][1]) !== unq(v)) conflicts.push(k);
  }
  const theirWraps = [...wraps], theirArgs = [...args];
  let front = 0;
  for (const u of oWraps) {
    if (runs(theirWraps, u)) continue;
    const after = !isOpen(theirWraps[theirWraps.length - 1]); // (after a program whose options don't end, ours would be one of them; and if it's among them, it may be what that one runs or a value)
    if (theirWraps.some((x) => program(x) === program(u) && !has(oWraps, x)) || hasRun(base.wrappers, u) || (!after && isOpen(u))) conflicts.push(program(u));
    else if (after) wraps.push(u), (added = true);
    else wraps.splice(front++, 0, u), (added = true);
  }
  for (const u of oArgs) {
    if (hasOption(theirArgs, u)) continue;
    if (theirArgs.some((x) => key(x) === key(u) && !has(oArgs, x))) conflicts.push(key(u) || u.join(" "));
    else if (!isOption(u[0])) args.unshift(u), (added = true); // (after an option it would be its value)
    else args.push(u), (added = true);
  }
  if (conflicts.length && !added) return { value: current ?? "", kept, conflicts }; // (none of ours can be put: another priority's aren't taken away for nothing)
  const value = serialize({ env, wrappers: wraps.flat(), args: args.flat() });
  return { value: value === serialize(parse(current)) ? current ?? "" : value, kept, conflicts };
}

const hasRun = (l: string[], u: Unit) => l.some((_, i) => same(l.slice(i, i + u.length), u));
/** That program with what's given to it, whatever follows; not its name given to another one (env -u gamescope) */
const runs = (l: Unit[], u: Unit) => l.some((x) => same(x.slice(0, u.length), u));
/** With its value, whatever follows it */
const hasOption = (l: Unit[], u: Unit) => l.some((x) => (isOption(u[0]) ? same(x.slice(0, u.length), u) : !isOption(x[0]) && hasRun(x, u)));
/** Every DLL of ours is set there, and only as we want it */
const setsDlls = (there: string, ours: string) => {
  const l = entries(there).flatMap(pairs);
  return entries(ours).flatMap(pairs).every((x) => { const of = l.filter((y) => y.split("=")[0] === x.split("=")[0]); return of.length > 0 && of.every((y) => y === x); });
};

/** Are all our options already present (even if there are others)? Not known, if what's there can't be read: they may be another command's */
export function contains(current: string, ours: string): boolean {
  if (!ours.trim()) return true;
  if (unreadable(current ?? "")) return false;
  const c = parse(current), o = parse(ours), args = options(c.args), wraps = programs(c.wrappers);
  return (
    o.env.every(([k, v]) => {
      const there = c.env.filter(([a]) => a === k).pop(); // (the last one is the one that counts)
      return !!there && (k === DLL ? setsDlls(there[1], v) : unq(there[1]) === unq(v));
    }) &&
    programs(o.wrappers).every((u) => runs(wraps, u)) &&
    options(o.args).every((u) => hasOption(args, u))
  );
}

/** `now` with what `was` had and is missing, each next to what it was next to. fit: what of it goes back, or null if it was changed since; where: where it can go */
function putBack<T>(now: T[], was: T[], eq: (a: T, b: T) => boolean, fit: (now: T[], x: T) => T | null, where = (_l: T[], i: number, _x: T) => i): T[] {
  const out = [...now], used = new Set<number>();
  const at: (T | null)[] = was.map((x) => { const i = out.findIndex((y, j) => !used.has(j) && eq(y, x)); return i < 0 ? null : (used.add(i), out[i]); });
  was.forEach((x, i) => {
    const back = at[i] === null ? fit(out, x) : null;
    if (back === null) return;
    const before = at.slice(0, i).reverse().find((y) => y !== null), after = at.slice(i + 1).find((y) => y !== null);
    const one = (Array.isArray(back) ? [...back] : back) as T; // (known by itself among others that say the same)
    out.splice(where(out, before != null ? out.lastIndexOf(before) + 1 : after != null ? out.indexOf(after) : 0, one), 0, one);
    at[i] = one;
  });
  return out;
}

/** Remove ours and restore whatever was there before and is missing, without deleting or changing what others added or changed later. */
export function restore(current: string, original: string, known: string[], protect: string[] = []): string {
  if (current === original || unreadable(current ?? "")) return current; // (as merge: what's whose can't be told, so nothing goes nor comes)
  const base = strip(current, known, protect), was = parse(original), cur = parse(current); // (theirs that's the same as ours goes too, and back where it was)
  // another value for the same thing that wasn't there: it was changed since, and that's what stays (unless both are there)
  const unlessChanged = (l: Unit[], here: Unit[], of: (u: Unit) => string) => (now: Unit[], u: Unit) => (!has(here, u) && now.some((x) => of(x) === of(u) && !has(l, x)) ? null : u);
  const env = putBack(base.env, was.env, (a, b) => a[0] === b[0] && (a[0] === DLL || unq(a[1]) === unq(b[1])),
    (now, [k, v]) => ((k === DLL || !cur.env.some(([a, b]) => a === k && unq(b) === unq(v))) && now.some(([a, b]) => a === k && (k === DLL || !was.env.some(([x, y]) => x === a && unq(y) === unq(b)))) ? null : [k, v] as [string, string]));
  const i = lastDll(env), j = lastDll(was.env);
  if (i >= 0 && j >= 0) {
    const old = entries(was.env[j][1]), here = entries(env[i][1]), l = putBack(here, old, (a, b) => a === b, unset);
    if (l.join(";") !== here.join(";")) env[i] = [DLL, quoted(env[i][1], l)];
    if (l.join(";") === old.join(";")) env[i] = [DLL, was.env[j][1]];
  }
  const wWas = programs(was.wrappers), aWas = options(was.args);
  const wrappers = putBack(programs(base.wrappers), wWas, same, unlessChanged(wWas, programs(cur.wrappers), program)).flat();
  const args = putBack(options(base.args), aWas, same, unlessChanged(aWas, options(cur.args), key), (l, n, u) => {
    const first = l.filter((x) => !isOption(x[0])).length; // (those go before any option)
    return isOption(u[0]) ? Math.max(n, first) : Math.min(n, first);
  }).flat();
  const value = serialize({ env, wrappers, args });
  return value === serialize(was) ? original : value; // (as it was written)
}

// "Restore my original options", whole: the copy's only looked at until Steam is seen with them, and then it's that very copy that goes.
// Steam and the backend are given (src/index.tsx; tests/frontend/restore.test.ts).

/** What was there before SweetSpot's first ones ("": none), and which copy it is */
export type Copy = { text: string; id: string };
/** done: Steam has them and the copy's gone · left: Steam has them, and it isn't known that the copy's gone · none: there's no copy
 * unclear: whose is what can't be told, nothing's written · not_now: they can't be read or have just changed, nothing's written
 * unconfirmed: it was asked for and Steam wasn't seen with them · partial: SweetSpot's known ones are out, and what's left isn't just what the
 * player had. Only "done" takes the copy away. */
export type Back = "done" | "partial" | "left" | "none" | "unclear" | "not_now" | "unconfirmed";

/** The game's launch options as Steam says them, from now until stop(). null: it hasn't said (which isn't having none) */
export type Live = { now: () => string | null; hear: (f: () => void) => () => void; until: (ok: (x: string) => boolean, ms?: number) => Promise<boolean>; stop: () => void };
const until = (now: Live["now"], hear: Live["hear"]): Live["until"] => (ok, ms) => new Promise((resolve) => {
  let deaf = () => {}, timer: ReturnType<typeof setTimeout> | undefined;
  const look = () => {
    const x = now();
    if (x !== null && ok(x)) deaf(), clearTimeout(timer), resolve(true);
  };
  deaf = hear(look);
  if (ms !== undefined) timer = setTimeout(() => { deaf(), resolve(false); }, ms);
  look();
});
export function live(register: (said: (d: any) => void) => { unregister: () => void } | undefined): Live {
  let said: string | null = null, reg: { unregister: () => void } | undefined;
  const all = new Set<() => void>(), now = () => said, hear = (f: () => void) => (all.add(f), () => void all.delete(f));
  try {
    reg = register((d) => {
      said = typeof d?.strLaunchOptions === "string" ? d.strLaunchOptions : null;
      for (const f of [...all]) f();
    });
  } catch {
    /* it stays not known */
  }
  return { now, hear, until: until(now, hear), stop: () => void setTimeout(() => reg?.unregister(), 0) }; // (it may be saying it right now)
}
/** What the two say when it's the same: each hears it in its own time, and one may still be at what there was before */
function both(a: Live, b: Live): Live {
  const now = () => { const x = a.now(), y = b.now(); return x !== null && y !== null && alike(x, y) ? y : null; };
  const hear = (f: () => void) => { const no = [a.hear(f), b.hear(f)]; return () => no.forEach((x) => x()); };
  return { now, hear, until: until(now, hear), stop: b.stop };
}

/** The player's own as they were, but for what another plugin says is its own */
const whole = (x: string, original: string, protect: string[]) =>
  alike(x, original) || alike(serialize(strip(x, protect.flatMap((t) => (ENV.test(t) ? [`${envText(t)} ${CMD}`] : [`${t} ${CMD}`, `${CMD} ${t}`])), [], [original])), original);
const envText = (t: string) => { const i = t.indexOf("=") + 1; return /\s/.test(t) && unq(t.slice(i)) === t.slice(i) ? `${t.slice(0, i)}"${t.slice(i)}"` : t; };
/** The same options, however they're written; to the letter, if they can't be read */
export const alike = (a: string, b: string) => a === b || (!unreadable(a) && !unreadable(b) && serialize(parse(a)) === serialize(parse(b)));

/** What was asked for in Steam, by game. Until Steam's been seen with it, what it says may be from before that: it proves nothing, not even when it's
 * what was hoped for. Each game has its watcher from the first press on, also with the panel closed, that hears everything in order; and as that
 * one could have been left behind, each press listens anew too, and only what both say is gone by. */
export function asking() {
  type Due = { seen: boolean };
  const games = new Map<number, { watcher: Live; due: Due | null }>();
  let ended = false;
  return {
    /** The plugin goes: nothing more is asked for nor listened for, not even by a press that's halfway */
    end: () => { ended = true; games.forEach((g) => g.watcher.stop()), games.clear(); },
    ended: () => ended,
    /** What Steam says of that game, for one press: stop() leaves the watcher on */
    listen: (appid: number, register: Parameters<typeof live>[0]): Live => {
      if (ended) return live(() => undefined); // (nobody's registered: it never says anything)
      let g = games.get(appid);
      if (!g || (!g.due && g.watcher.now() === null)) {
        g?.watcher.stop();
        games.set(appid, (g = { watcher: live(register), due: null }));
      }
      return both(g.watcher, live(register));
    },
    /** Whether what `steam` says can be gone by, waiting for a while if it can't. Until then nothing's asked for, not even the same again: seeing the first
     * one would be taken for the second, that may still come over what the player has put since. */
    clear: async (appid: number, steam: Live, ms = 5000): Promise<boolean> => {
      const due = games.get(appid)?.due;
      return !due || due.seen || steam.until(() => due.seen, ms);
    },
    /** Asks for it; true: Steam's been seen with it */
    put: async (appid: number, to: string, steam: Live, write: (x: string) => void, ms = 5000): Promise<boolean> => {
      const g = games.get(appid);
      if (ended || !g) return false;
      const due: Due = (g.due = { seen: false });
      void g.watcher.until((x) => alike(x, to) && (due.seen = true));
      try {
        write(to);
      } catch {
        return false; // (it may have got there)
      }
      return steam.until((x) => alike(x, to), ms);
    },
  };
}
export type Asking = ReturnType<typeof asking>;

/** What Steam should have by now, or null if it can't be told. Something that's in neither the player's nor what's known to be SweetSpot's may be
 * the player's or of a recommendation that's no longer there: unless some of SweetSpot's is recognised, it isn't taken for put back. */
export function wanted(now: string, original: string, known: string[], protect: string[]): string | null {
  const to = restore(now, original, known, protect);
  if (unreadable(original) || unreadable(to)) return null; // (`now` that can't be read comes back as it is)
  return whole(to, original, protect) || !alike(serialize(strip(now, known, protect)), now) ? to : null;
}

/** copy and drop are orders: they throw if the game isn't that one any more (orders.ts), which goes on up. clear and put: asking()'s, for this game. */
export async function launchBack(d: {
  copy: () => Promise<Copy | null>; drop: (id: string) => Promise<boolean>; refused: (e: unknown) => boolean;
  steam: Live; clear: () => Promise<boolean>; put: (to: string) => Promise<boolean>; known: string[]; protect: string[]; ms?: number;
}): Promise<Back> {
  const ms = d.ms ?? 5000;
  const soon = <T,>(p: Promise<T>) => { // (a backend that never answers doesn't hold the game's buttons for ever)
    let t: ReturnType<typeof setTimeout>;
    return Promise.race([p, new Promise<never>((_, no) => { t = setTimeout(() => no(new Error("no answer")), ms); })]).finally(() => clearTimeout(t));
  };
  const look = async (): Promise<Copy | null | undefined> => {
    try {
      const c = await soon(d.copy());
      return c === null || (typeof c?.text === "string" && typeof c.id === "string") ? c : undefined;
    } catch (e) {
      if (d.refused(e)) throw e;
      return undefined;
    }
  };
  const first = await look();
  if (!first) return first === null ? "none" : "not_now";
  if (!(await d.clear())) return "unconfirmed"; // something asked for before is still to be seen
  if (!(await d.steam.until(() => true, ms))) return "not_now";
  const now = d.steam.now();
  if (now === null) return "not_now";
  const to = wanted(now, first.text, d.known, d.protect);
  if (to === null) return "unclear";
  // Right before writing: still this game's, this copy and these options
  if ((await look())?.id !== first.id || d.steam.now() !== now) return "not_now";
  if (!alike(to, now) && !(await d.put(to))) return "unconfirmed";
  if (!whole(to, first.text, d.protect)) return "partial"; // (added since, or SweetSpot's of a recommendation that has changed: the copy's what tells)
  try {
    return (await soon(d.drop(first.id))) === true ? "done" : "left";
  } catch (e) {
    if (d.refused(e)) throw e;
    return "left";
  }
}
