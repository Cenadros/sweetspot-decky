// What SweetSpot can do for a game and the game's state, as the backend decided them (py_modules/advisor/
// capabilities.py, docs/CAPABILITIES.md). This file only turns the backend's stable codes into words: no rule lives
// here, so the panel, the game list, the library label and the launch notice can't disagree.
import { Focusable } from "@decky/ui";
import { t } from "./i18n";
import type { Seen } from "./firstscreen";

export type CapStatus = "ready" | "pending" | "read_only" | "external" | "unavailable" | "unknown" | "failed";
export type Cap = { status: CapStatus; reason: string | null; next: string | null; source: string | null };
export type Part = "graphics" | "power" | "fps_limit";
export type StateCode =
  | "incomplete" | "analysing" | "no_functions" | "goal_missed" | "improve" | "not_optimized" | "apply_pending"
  | "measure_only" | "measure_pending" | "applied" | "configured" | "optimized";
export type Line = { code: string; parts?: Part[]; part?: Part; when?: "open" | "close" | "confirm"; reason?: string | null;
  reasons?: Record<string, string>; blocked?: Record<string, string>; sessions?: number; fps?: number | null; why?: string | null; from?: string;
  at?: { fps: number; watts: number } | null; goal?: string;
  now?: number | null; would?: number | null; watts?: number };
export type Action = { id: string; parts?: Part[]; secondary?: boolean };
export type Eval = {
  obs_epoch?: number;
  whose?: string | null; // whose this is (game_state); null: it changed as it was looked at
  goal: string;
  caps: Record<Part, Cap> & { measure: Record<string, Cap> };
  config: Record<string, { matches?: boolean | null; applied?: boolean; wait?: "open" | "close" | "confirm" | null;
    current?: number | null; recommended?: number | null; no_recommendation?: boolean }>;
  state: { code: StateCode; tone: "ok" | "warn" | "bad" | "info" | "muted"; actions: Action[]; lines: Line[];
    summary: { can_change: Part[]; can_measure: string[]; later: Part[]; unknown_measure: boolean } };
  folded: boolean;
  perf: { sessions: number; verdict: "meets" | "misses" | null; target?: number | null; evidence?: string | null; seen?: Seen | null };
};

const PARTS: Part[] = ["graphics", "power", "fps_limit"];
const METRICS = ["fps", "stability", "apu_w", "battery", "temp", "gpu"];

export const stateLabel = (c: StateCode) => t(("caps.state." + c) as any);
export const stateTone = (e: Eval) => e.state.tone;

/** "gráficos, límite de potencia y límite de FPS" */
export function partList(parts: string[], key = "caps.part."): string {
  const w = parts.map((p) => t((key + p) as any));
  return w.length <= 1 ? w.join("") : `${w.slice(0, -1).join(", ")} ${t("caps.and")} ${w[w.length - 1]}`;
}

/** The lines under the state: what was applied, what waits, what failed, who else owns what. without: the ones told elsewhere, by their code. */
export function stateLines(e: Eval, without: string[] = []): string[] {
  const out: string[] = [];
  for (const l of e.state.lines) {
    if (without.includes(l.code)) continue;
    if (l.code === "applied" && l.parts?.length) out.push(t("caps.line.applied", { parts: partList(l.parts) }));
    else if (l.code === "waiting" && l.parts?.length)
      out.push(t(("caps.line.waiting." + l.when) as any, { parts: partList(l.parts) }));
    else if (l.code === "not_applied" && l.parts?.length) {
      // and, for a part that can't be retried now, why (its capability went away meanwhile)
      const why = Object.entries(l.blocked ?? {}).map(([k, r]) => {
        const s = t(`caps.why.${k}.${r}` as any);
        if (s !== `caps.why.${k}.${r}`) return s;
        const g = t(`caps.why.${r}` as any);
        return g !== `caps.why.${r}` ? g : t("caps.why.gone"); // never a raw key
      });
      out.push([t("caps.line.notApplied", { parts: partList(l.parts) }), ...why, why.length ? t("caps.line.restoreHint") : ""]
        .filter(Boolean).join(" "));
    }
    else if (l.code === "external" && l.part)
      out.push(t(("caps.line.external." + l.reason) as any) + (l.would != null ? ` ${t("caps.line.would", { w: l.would })}` : ""));
    else if (l.code === "suggestion") out.push(t("caps.line.suggestion", { w: l.watts ?? "" }));
    else if (l.code === "pending" && l.part === "graphics") out.push(t("caps.line.gfxPending"));
    else if (l.code === "read_only" && l.part === "graphics") out.push(t(l.reason === "manual" ? "caps.line.gfxManual" : "caps.line.gfxToLearn"));
    else if (l.code === "already_matched") out.push(t("caps.line.alreadyMatched"));
    else if (l.code === "estimate" && l.from) out.push(t(`caps.line.estimate.${l.from}` as any));
    else if (l.code === "lighter" && l.from)
      out.push(t(`caps.line.lighter.${l.why ?? (l.watts != null ? "watts" : "gfx")}` as any,
        { w: l.watts ?? "", fps: l.fps ?? "", p: t(`preset.${l.from}` as any), q: t(`preset.${l.goal}` as any) }));
    else if (l.code === "first" && l.from)
      out.push(t(`caps.line.first.${l.from}` as any, { w: l.watts ?? "", fps: l.fps ?? "", aw: l.at?.watts ?? "", afps: l.at?.fps ?? "" }));
    else if (l.code === "not_checked") {
      out.push(l.fps
        ? (l.sessions ? t(l.sessions === 1 ? "caps.line.sessionsAt.one" : "caps.line.sessionsAt", { n: l.sessions, fps: l.fps })
          : t("caps.line.noSessionsAt", { fps: l.fps }))
        : l.sessions ? t(l.sessions === 1 ? "caps.line.sessions.one" : "caps.line.sessions", { n: l.sessions }) : t("caps.line.noSessions"));
      if (l.why === "resolution_unknown") out.push(t("caps.line.noResolution"));
      if (l.why === "fg_on" || l.why === "fg_ambiguous") out.push(t(`caps.line.${l.why}` as any));
    }
  }
  return out;
}

/** What Optimize would apply now, in words: "Aplicar potencia y FPS". */
export function optimizeLabel(e: Eval): string | null {
  const a = e.state.actions.find((x) => x.id === "optimize");
  if (!a?.parts?.length) return null;
  return a.parts.length === 3 ? t("caps.optimize.all") : t("caps.optimize.some", { parts: partList(a.parts, "caps.short.") });
}

function word(part: string, c: Cap): string {
  if (c.status === "read_only") return t(c.reason === "manual" ? "caps.st.manual" : "caps.st.toLearn");
  if (c.status === "external") return t(["player_owns", "has_limit", "in_profile"].includes(c.reason ?? "") ? "caps.st.yours" : "caps.st.otherPlugin");
  if (c.status === "unknown") return t(part === "measure" ? "caps.st.afterPlaying" : "caps.st.checking");
  return t(("caps.st." + c.status) as any);
}

function why(part: string, c: Cap): string {
  if (!c.reason || c.status === "ready" || c.status === "unknown") return part === "measure" && c.status === "unknown" ? t("caps.why.measureLater") : "";
  const specific = `caps.why.${part}.${c.reason}`;
  const s = t(specific as any);
  return s !== specific ? s : t(("caps.why." + c.reason) as any);
}

/** What SweetSpot doesn't change here, and why: whose it is, or what's missing (what it will once the game has been opened isn't one) */
export function heldParts(e: Eval): [string, string][] {
  return PARTS.filter((p) => !["ready", "unknown", "pending"].includes(e.caps[p].status)).map((p) => {
    const own = e.state.lines.filter((l) => l.code === "external" && l.part === p);
    const said = own.length ? stateLines({ ...e, state: { ...e.state, lines: own } }).join(" ") : "";
    return [t(("caps.name." + p) as any), said || why(p, e.caps[p]) || word(p, e.caps[p])];
  });
}

const ICON: Record<CapStatus, string> = { ready: "✓", pending: "◷", read_only: "◉", external: "↗", unavailable: "–", unknown: "?", failed: "✕" };

/** "What I can do with this game": folded to one line when every relevant capability works; open, with only what's
 * missing on its own line (reason and what unlocks it), when something is missing, failed or can be unlocked. */
export function CapsCard({ e, open, setOpen }: { e: Eval; open: string | null; setOpen: (x: string | null) => void }) {
  const caps = e.caps;
  const ready = PARTS.filter((p) => caps[p].status === "ready");
  const measReady = METRICS.filter((m) => caps.measure[m]?.status === "ready");
  const measUnknown = METRICS.every((m) => (caps.measure[m]?.status ?? "unknown") === "unknown");
  const measNone = METRICS.every((m) => caps.measure[m]?.status === "unavailable");
  const can: string[] = [];
  if (ready.length) can.push(partList(ready));
  if (measReady.length) can.push(t("caps.measureList", { list: partList(measReady.filter((m) => m !== "stability"), "caps.metric.") }));
  const summary = (can.length ? t("caps.can", { list: can.join(` ${t("caps.and")} `) }) : t("caps.cantChange")) +
    (measUnknown ? `. ${t("caps.why.measureLater")}` : "");
  const rows: [string, Cap][] = PARTS.filter((p) => caps[p].status !== "ready").map((p) => [p, caps[p]] as [string, Cap]);
  // Measuring as one row: unknown before the first session, or not available at all
  if (measUnknown) rows.push(["measure", { status: "unknown", reason: "no_session_yet", next: "play", source: null }]);
  else if (measNone) rows.push(["measure", { status: "unavailable", reason: "no_sensor", next: null, source: null }]);
  const folded = e.folded && !open;
  const isOpen = !e.folded || open === "caps";
  return (
    <div className="aa-card aa-pane">
      <Focusable className="aa-caps-h" onActivate={() => e.folded && setOpen(isOpen ? null : "caps")}
        onClick={() => e.folded && setOpen(isOpen ? null : "caps")}>
        <span className="aa-sub">{t("caps.title")}</span>
        {e.folded && <span className="aa-goal-hint">{isOpen ? t("caps.hide") : t("caps.show")}</span>}
      </Focusable>
      <div className="aa-cap-row">
        <span className="aa-cap-i aa-s-ok">{can.length ? "✓" : "–"}</span>
        <span className="aa-cap-n">{summary}</span>
      </div>
      {!folded && isOpen && rows.map(([p, c]) => (
        <div key={p} className="aa-cap-row">
          <span className={`aa-cap-i aa-s-${c.status}`}>{ICON[c.status]}</span>
          <span className="aa-cap-n">
            {t(("caps.name." + p) as any)}
            {why(p, c) && <small>{why(p, c)}</small>}
          </span>
          <span className={`aa-cap-s aa-s-${c.status}`}>{word(p, c)}</span>
        </div>
      ))}
    </div>
  );
}

export const CAPS_CSS = `
.aa-caps-h{display:flex;justify-content:space-between;align-items:center;gap:8px}
.aa-caps-h.gpfocus{outline:2px solid #fff;border-radius:6px}
.aa-cap-row{display:flex;align-items:flex-start;gap:8px;padding:4px 0;font-size:13px;line-height:1.35}
.aa-cap-n{flex:1;min-width:0}
.aa-cap-n small{display:block;font-size:11px;opacity:.65;margin-top:2px}
.aa-cap-i{flex:none;width:14px;text-align:center;font-weight:700}
.aa-cap-s{flex:none;font-size:12px;font-weight:700;white-space:nowrap}
.aa-s-ok,.aa-s-ready{color:#6fdcae}.aa-s-pending{color:#8cc8ff}.aa-s-read_only,.aa-s-external{color:#c7cbd1}
.aa-s-unavailable{color:#9aa0a8}.aa-s-unknown{color:#f0b35a}.aa-s-failed{color:#ff8f8f}
.aa-chip.aa-bad{background:#3a1d1d;color:#ff8f8f}
`;
