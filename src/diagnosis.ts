// The diagnosis' preview (docs/design/b08/DIAGNOSTICS.md): what's told of the document the backend made, and how it's asked for. No React
// nor Decky here: tests/frontend/diagnosis.test.ts. All that's shown comes from the document's own text, that's shown whole at the end.

export type Answer = { ok: boolean; text?: string };
/** A text (its key and what goes in it), or what's said as it is */
export type Said = { k: string; v?: Record<string, string | number> } | string;
export type Section = { title: string; rows: [Said, Said][] };
export type View = { sections: Section[]; raw: string[] };

export const SCHEMA = "sweetspot.diagnostics", V = 2;
/** It looks at every game: longer than other reads */
export const WAIT_MS = 30_000;
const PIECE = 600; // characters of the document that the pad goes through at each step
const ROWS = 5; // and rows of a section: more of them, at their longest, don't fit in a small window, and the pad would pass over what's in the middle

/** A section's rows, in the steps the pad goes through them */
export const steps = <T,>(rows: T[]): T[][] => Array.from({ length: Math.ceil(rows.length / ROWS) }, (_, i) => rows.slice(i * ROWS, (i + 1) * ROWS));

export const PARTS: Record<string, string> = { graphics: "caps.name.graphics", power: "caps.name.power", fps_limit: "caps.name.fps_limit",
  fps: "diag.m.fps", stability: "diag.m.stability", apu_w: "diag.m.apu_w", battery: "diag.m.battery", temp: "diag.m.temp", gpu: "diag.m.gpu" };
export const STATUSES = ["ready", "pending", "read_only", "external", "unavailable", "unknown", "failed"];
export const VERDICTS = ["met", "reached", "unstable", "below", "unknown"];
export const FIGURES: Record<string, string> = { fps_of_target_pct: "%", low_of_target_pct: "%", apu_w: "W", temp_c: "°C", gpu_pct: "%", battery_pct_h: "%/h", minutes: "min" };
export const CONSOLES: Record<string, string> = { rog_ally_x: "ROG Ally X", steam_deck_lcd: "Steam Deck LCD", steam_deck_oled: "Steam Deck OLED",
  rog_ally: "ROG Ally", legion_go: "Legion Go", legion_go_s: "Legion Go S", msi_claw: "MSI Claw" };

const some = (d: Record<string, number>) => Object.entries(d).filter(([, n]) => n > 0);

/** null: it isn't a document this version knows how to tell. t: a text by its key; num: a number as it's written in that language */
export function view(text: string, t: (k: string) => string, num: (n: number) => string): View | null {
  try {
    const d = JSON.parse(text);
    if (d.schema !== SCHEMA || d.v !== V) return null;
    const list = (d_: Record<string, number>, at: string) => some(d_).map(([k, n]) => `${t(at + k)}: ${num(n)}`).join(" · ") || "—";
    const figure = (k: string): Said => {
      const m = d.metrics[k], u = FIGURES[k];
      return m.p50 === null ? { k: m.n ? "diag.few" : "diag.none", v: { n: m.n } }
        : { k: "diag.spread", v: { mid: `${num(m.p50)} ${u}`, lo: num(m.p25), hi: num(m.p75), n: m.n } };
    };
    const all = (x: Record<string, number>) => Object.values(x).reduce((a, b) => a + b, 0);
    const left = all(d.left_out), doubt = d.sessions.total - all(d.sessions.verdicts); // (those with no verdict: it can't be told which session it is)
    const sections: Section[] = [
      { title: "diag.about", rows: [[{ k: "diag.version" }, d.plugin ? d.plugin.join(".") : "—"], [{ k: "diag.console" }, d.device ? CONSOLES[d.device] ?? { k: "diag.generic" } : "—"]] },
      { title: "diag.games", rows: [[{ k: "diag.total" }, num(d.games.total)], ...some(d.games.states).map(([k, n]): [Said, Said] => [{ k: `caps.state.${k}` }, num(n)])] },
      { title: "diag.can", rows: d.games.total ? Object.keys(PARTS).map((p): [Said, Said] => [{ k: PARTS[p] }, list(d.games.can[p].status, "diag.s.")]) : [] },
      { title: "diag.sessions", rows: [[{ k: "diag.total" }, num(d.sessions.total)], ...VERDICTS.filter((k) => d.sessions.verdicts[k]).map((k): [Said, Said] => [{ k: `diag.v.${k}` }, num(d.sessions.verdicts[k])]),
        ...(doubt > 0 ? [[{ k: "diag.doubt" }, num(doubt)] as [Said, Said]] : [])] },
      { title: "diag.metrics", rows: d.sessions.total ? Object.keys(FIGURES).map((k): [Said, Said] => [{ k: `diag.f.${k}` }, figure(k)]) : [] },
      { title: "diag.left", rows: left ? [[{ k: "diag.total" }, num(left)]] : [] },
    ];
    return {
      sections: sections.filter((s) => s.rows.length),
      raw: text.match(new RegExp(`.{1,${PIECE}}`, "gs")) ?? [],
    };
  } catch {
    return null; // it isn't what it should be
  }
}

export type Phase = "idle" | "loading" | "failed";
/** The button (within: gives up when it takes too long): it asks only when it's pressed, once at a time. What comes once the panel has been left isn't shown, though it's open again */
export function asker(ask: () => Promise<Answer>, on: { phase: (p: Phase) => void; show: (text: string) => boolean },
  within: (p: Promise<Answer>) => Promise<Answer>) {
  let busy = 0, last = 0, here = true; // busy: the press that's being waited for
  return {
    press: async () => {
      if (busy || !here) return;
      const mine = (busy = ++last);
      on.phase("loading");
      const r = await within(Promise.resolve().then(ask)).catch(() => ({ ok: false }) as Answer);
      if (busy !== mine) return;
      busy = 0;
      on.phase(r.ok && r.text && on.show(r.text) ? "idle" : "failed");
    },
    gone: () => { here = false; busy = 0; on.phase("idle"); },
    back: () => { here = true; },
  };
}
