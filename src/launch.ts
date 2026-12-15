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

/** WINEDLLOVERRIDES is merged per DLL; the value already present wins. */
function mergeDll(cur: string, ours: string): string {
  const items = (v: string) => unq(v).split(";").filter(Boolean);
  const name = (x: string) => x.split("=")[0].toLowerCase();
  const out = items(cur);
  for (const x of items(ours)) if (!out.some((y) => name(y) === name(x))) out.push(x);
  return `"${out.join(";")}"`;
}

/** Removes from `current` whatever we recognize as ours (any known recommendation for this game). */
export function strip(current: string, known: string[], protect: string[] = []): Parsed {
  const p = parse(current);
  const prot = new Set(protect);
  const kp = known.map(parse);
  const kEnv = new Set(kp.flatMap((k) => k.env.map(([a, b]) => `${a}=${unq(b)}`)));
  const kWrap = new Set(kp.flatMap((k) => k.wrappers));
  const kArgs = new Set(kp.flatMap((k) => k.args));
  // WINEDLLOVERRIDES: remove only our DLLs, keeping other people's (e.g. OptiScaler's dxgi)
  const kDll = new Set(
    kp.flatMap((k) => k.env.filter(([a]) => a === "WINEDLLOVERRIDES").flatMap(([, v]) => unq(v).split(";")))
  );
  const protDll = new Set(
    protect.filter((x) => x.startsWith("WINEDLLOVERRIDES=")).flatMap((x) => unq(x.slice(17)).split(";"))
  );
  const env = p.env
    .map(([a, b]): [string, string] => {
      if (a !== "WINEDLLOVERRIDES" || prot.has(`${a}=${b}`)) return [a, b];
      const left = unq(b).split(";").filter((x) => x && (protDll.has(x) || !kDll.has(x)));
      return [a, left.length ? `"${left.join(";")}"` : ""];
    })
    .filter(([a, b]) => !(a === "WINEDLLOVERRIDES" && !b));
  return {
    env: env.filter(([a, b]) => a === "WINEDLLOVERRIDES" || prot.has(`${a}=${b}`) || !kEnv.has(`${a}=${unq(b)}`)),
    wrappers: p.wrappers.filter((w) => prot.has(w) || !kWrap.has(w)),
    args: p.args.filter((a) => prot.has(a) || !kArgs.has(a)),
  };
}

export interface MergeResult {
  value: string;
  kept: string[]; // foreign options that are kept
  conflicts: string[]; // our variables that are not set because they already have another value
}

export function merge(current: string, ours: string, known: string[], protect: string[] = []): MergeResult {
  const base = strip(current, known, protect);
  const kept = [...base.env.map(([k, v]) => `${k}=${v}`), ...base.wrappers, ...base.args];
  const o = parse(ours);
  const conflicts: string[] = [];
  const env = [...base.env];
  for (const [k, v] of o.env) {
    const i = env.findIndex(([a]) => a === k);
    if (i < 0) env.push([k, v]);
    else if (k === "WINEDLLOVERRIDES") env[i] = [k, mergeDll(env[i][1], v)];
    else if (unq(env[i][1]) !== unq(v)) conflicts.push(k);
  }
  const wrappers = [...base.wrappers, ...o.wrappers.filter((w) => !base.wrappers.includes(w))];
  const args = [...base.args, ...o.args.filter((a) => !base.args.includes(a))];
  return { value: serialize({ env, wrappers, args }), kept, conflicts };
}

/** Are all our options already present (even if there are others)? */
export function contains(current: string, ours: string): boolean {
  if (!ours.trim()) return true;
  const c = parse(current);
  const o = parse(ours);
  const dll = (v: string) => unq(v).split(";").map((x) => x.toLowerCase());
  return (
    o.env.every(([k, v]) =>
      c.env.some(([a, b]) =>
        a === k && (k === "WINEDLLOVERRIDES" ? dll(v).every((x) => dll(b).includes(x)) : unq(b) === unq(v))
      )
    ) &&
    o.wrappers.every((w) => c.wrappers.includes(w)) &&
    o.args.every((a) => c.args.includes(a))
  );
}

/** Remove ours and restore whatever was there before and is missing (without deleting what others added later). */
export function restore(current: string, original: string, known: string[], protect: string[] = []): string {
  const base = strip(current, known, protect);
  const orig = parse(original);
  for (const [k, v] of orig.env) if (!base.env.some(([a]) => a === k)) base.env.push([k, v]);
  for (const w of orig.wrappers) if (!base.wrappers.includes(w)) base.wrappers.push(w);
  for (const a of orig.args) if (!base.args.includes(a)) base.args.push(a);
  return serialize(base);
}
