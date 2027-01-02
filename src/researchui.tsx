// Optional AI research (block U3): Advanced settings, the consent notice, the game's card and "what is sent".
// The content comes from research.ts; this file only draws it and calls the backend. Design: docs/design/u3 (rev. 5).
import { callable, toaster } from "@decky/api";
import { DialogButton, Focusable, ModalRoot, ToggleField, showModal } from "@decky/ui";
import { Fragment, useEffect, useRef, useState } from "react";
import { t } from "./i18n";
import * as RS from "./research";
import { look } from "./look";
import { Another, readsOf } from "./looks";
import { order } from "./order";
import { refusedText } from "./refused";
import { ordersOn } from "./orders";

const getSettings = callable<[], RS.Settings>("get_research_settings");
const getInstall = callable<[], { ludusavi: { present: boolean; entries: number; licence: boolean } }>("get_install_info");
const setResearch = callable<[enabled: boolean, version: number], { ok: boolean; code?: string; error?: string } & Partial<RS.Settings>>("set_research");
const closeNotice = callable<[], RS.Settings>("close_research_notice");
const deleteAll = callable<[], { ok: boolean; code?: string; error?: string; games?: number; failed?: number[] }>("delete_research_results");

/** Text of a research.ts T */
export const rt = (x: RS.T | null | undefined) => (x ? t(x.k as any, x.v) : "");
const toast = (body: string) => toaster.toast({ title: "SweetSpot", body });
/** An order about a game's research, on the view (or the dialog) of `whose`. Another game's by now, or not known: that's its answer. */
async function ask<T extends { ok: boolean }>(whose: string | undefined, name: string, appid: number, ...args: unknown[]) {
  const o = ordersOn(order, whose);
  const r = await o<T>(name)(appid, ...args).catch((e) => ({ ok: false, error: String(e) }) as any);
  const no = o.refused();
  return (no === null ? r : { ok: false, code: "outside", error: refusedText(no) }) as T & { code?: string | null; error?: string };
}

// ----- the last outcome of each game's research (the backend's "research" event), shown on its card
const outcomes = new Map<number, RS.Outcome>();
// appid: a research of that game started, ended or was cancelled; null: proposals changed (deleted, discarded)
const listeners = new Set<(appid: number | null, c: RS.Change) => void>();
/** The shortcut opens another game now: how the last one's ended isn't this one's. */
export const forgetOutcome = (appid: number) => void outcomes.delete(appid);
// every change of the research state; a write that succeeded says so (and gives the new state when it has it)
const changed = (appid: number | null = null, c: RS.Change = {}) => listeners.forEach((f) => f(appid, c));
/** For the bench: a change notified as the dialogs do */
export const researchChanged = changed;
export function researchEvent(appid: number, detail: string) {
  try {
    const o: RS.Outcome = JSON.parse(detail);
    if (o.ok) outcomes.delete(appid); // the new proposal is in force: no failed attempt to tell
    else outcomes.set(appid, o);
  } catch {
    outcomes.set(appid, { ok: false, code: "provider_error" });
  }
  changed(appid);
}
/** Redraws on every research change and calls on(appid) for it */
function useResearchChanges(on: (appid: number | null, c: RS.Change) => void, deps: any[]) {
  const [, set] = useState(0);
  useEffect(() => {
    const f = (a: number | null, c: RS.Change) => {
      set((n) => n + 1);
      on(a, c);
    };
    listeners.add(f);
    return () => void listeners.delete(f);
  }, deps);
}
/** The current time in seconds, moving every TICK_MS while `on` (the running card's elapsed minutes) */
function useNow(on: boolean) {
  const [now, setNow] = useState(Date.now() / 1000);
  useEffect(() => {
    if (!on) return;
    setNow(Date.now() / 1000);
    const id = setInterval(() => setNow(Date.now() / 1000), RS.TICK_MS);
    return () => clearInterval(id);
  }, [on]);
  return on ? now : Date.now() / 1000;
}

// ----- design 24: the settings table's AI mark and its legend (with the research off too)
export const AiMark = () => <span className="aa-rs-ai">{t("rs.table.aiChip" as any)}</span>;
export const AiLegend = () => (
  <div className="aa-rs-small">
    <AiMark /> {t("rs.table.legend" as any)}
  </div>
);
export function ProposalChip({ research, applied }: { research: RS.GameResearch | null | undefined; applied: boolean }) {
  const c = RS.proposalChip(research ?? null, applied);
  return c ? <span className="aa-rs-chip aa-rs-chip-ai">{rt(c.t)}</span> : null;
}

// ----- a card of research.ts, drawn
function CardView({ c, on, busy }: { c: RS.Card; on: (id: string) => void; busy?: boolean }) {
  return (
    <div className={`aa-card aa-pane aa-rs aa-rs-${c.tone}`} data-screen={c.id}>
      <div className="aa-rs-h">
        <span>{rt(c.title)}</span>
        {c.chips.map((x, i) => (
          <span key={i} className={`aa-rs-chip aa-rs-chip-${x.tone}`}>{rt(x.t)}</span>
        ))}
      </div>
      {c.kv.length > 0 && (
        <div className="aa-rs-kv">
          {c.kv.map(([k, v], i) => (
            <Fragment key={i}>
              <span>{rt(k)}</span>
              <b>{rt(v)}</b>
            </Fragment>
          ))}
        </div>
      )}
      {c.lines.map((l, i) => (
        <div key={i} className="aa-note">{rt(l)}</div>
      ))}
      {c.box && <div className={`aa-rs-box aa-rs-box-${c.box.tone}`}>{rt(c.box.t)}</div>}
      {c.buttons.map((b, i) => (
        <DialogButton key={b.id} className={(b.focus ? "aa-secondary aa-rs-main" : "aa-secondary") + (i === c.buttons.findIndex((x) => !x.disabled) ? " aa-rs-first" : "") + (b.id === "closeNotice" ? " aa-rs-leaves" : "")}
          disabled={busy || b.disabled} onClick={() => on(b.id)}>
          {rt(b.t)}
        </DialogButton>
      ))}
      {c.note && <div className="aa-rs-small">{rt(c.note)}</div>}
    </div>
  );
}

// ----- U3 dialogs. Steam mounts showModal in another document (the main window), where the panel's <style> does not
// exist: each dialog carries its own stylesheet (MODAL_CSS) and the sizes that matter are inline, so it never depends on
// the panel's CSS. A name and its value are separate elements with a space between them, readable even unstyled.
export const MODAL_CSS = `
.aa-rs-modal{display:flex;flex-direction:column;gap:10px;max-width:560px;color:#d6dae0}
.aa-rs-mt{font-size:18px;font-weight:700;color:#fff}
.aa-rs-lead{font-size:13px;line-height:1.45;color:#d6dae0}
.aa-rs-modal .aa-rs-small{font-size:11.5px;line-height:1.4;color:#8b929a}
.aa-rs-modal .aa-note{font-size:13px;line-height:1.45;color:#c4c9cf}
.aa-rs-stop{padding:6px 8px;border-radius:6px;font-size:13px;line-height:1.4}
.aa-rs-stop.gpfocus{background:rgba(255,255,255,.08);box-shadow:inset 0 0 0 2px rgba(255,255,255,.5)}
.aa-rs-sk{display:block;font-size:11px;font-weight:600;letter-spacing:.04em;text-transform:uppercase;color:#8b929a;margin-bottom:1px}
.aa-rs-row{border-top:1px solid rgba(255,255,255,.06)}
.aa-rs-row b,.aa-rs-mkv b{font-weight:600;text-align:right;overflow-wrap:anywhere}
.aa-rs-more{border-top:1px solid rgba(255,255,255,.08)}
.aa-rs-modal .aa-primary{background:#1a9fff !important;color:#fff !important;font-weight:700;min-height:44px}
.aa-rs-modal .aa-primary.gpfocus{background:#4cb4ff !important}
.aa-rs-modal .aa-rs-locked,.aa-rs-modal .aa-rs-locked.gpfocus,.aa-rs-modal .aa-primary.Disabled,
.aa-rs-modal .aa-primary.Disabled.gpfocus,.aa-rs-modal .aa-primary[disabled],.aa-rs-modal .aa-primary:disabled{
background:#2a2f38 !important;color:#8b929a !important;box-shadow:inset 0 0 0 1px #4a515c !important;font-weight:600}
.aa-rs-modal .aa-rs-locked.gpfocus,.aa-rs-modal .aa-primary.Disabled.gpfocus{box-shadow:inset 0 0 0 2px #8b929a !important}
.aa-rs-modal .aa-rs-lock{display:inline-block;width:12px;height:12px;margin-right:7px;vertical-align:-1px}
.aa-rs-modal .aa-rs-lock svg{display:block;width:12px;height:12px;fill:currentColor}
.aa-rs-modal .aa-secondary{min-height:40px;font-size:13px}
.aa-rs-btns{display:flex;flex-direction:row;gap:8px}.aa-rs-btns>*{flex:1;min-width:0}
`;
// inline: what the end check and the layout need, whatever stylesheet the document has
// at most what leaves the title, the hint, the buttons' margin and Steam's bottom bar on screen (854x508 included)
const S_SCROLL = { display: "flex", flexDirection: "column", gap: "6px", maxHeight: "min(520px, calc(100vh - 250px))", overflowY: "auto",
  padding: "2px 4px 2px 0", boxSizing: "border-box" } as const;
const S_ROW = { display: "flex", justifyContent: "space-between", alignItems: "baseline", gap: "12px" } as const;
const S_KV = { display: "grid", gridTemplateColumns: "auto 1fr", gap: "5px 12px" } as const;
const S_BTNS = { display: "flex", flexDirection: "row", gap: "8px" } as const;
const S_MORE = { fontSize: "12px", color: "#8cc8ff", textAlign: "center", paddingTop: "4px" } as const;

export function ModalBody({ children, root }: { children: any; root?: { current: HTMLDivElement | null } }) {
  return (
    <div className="aa-rs-modal" ref={root as any}>
      <style>{MODAL_CSS}</style>
      {children}
    </div>
  );
}
// `first`: the row asks for the focus, and its first button is the safe one (Cancel, Not now, Back). Steam does not
// rely on it: a dialog opens on its first focusable in document order (V4: 06 opened on its toggle, above the row).
export const Btns = ({ children, first }: { children: any; first?: boolean }) => (
  <Focusable className="aa-rs-btns" flow-children="horizontal" style={S_BTNS} preferredFocus={first}>{children}</Focusable>
);
// The dialog's first focus goes to its .aa-rs-safe button (Cancel), pad and document focus alike (Steam's pad focus
// follows the document's): Steam gives it to the first focusable, a toggle above the row in 06 (V4). It is handed over
// once, only while the focus is still where Steam put it and the player pressed or touched nothing; if Steam takes it
// back to that same place without the player, once more. Once the player moves, it is never taken.
const PLAYER_INPUT = ["keydown", "vgp_onbuttondown", "pointerdown", "touchstart", "wheel"];
function useFirstFocus() {
  const root = useRef<HTMLDivElement>(null);
  useEffect(() => {
    const m = root.current, d = m?.ownerDocument, w = d?.defaultView;
    if (!m || !d || !w) return;
    let initial: Element | null = null, gaveTo = 0, done = false, input = false, moved = false, handedAt = 0;
    const ids: number[] = [];
    const safe = () => m.querySelector(".aa-rs-safe") as HTMLElement | null;
    const isSafe = (x: Element) => { const c = safe(); return !!c && (x === c || c.contains(x)); };
    const settle = () => {
      const a = d.activeElement, c = safe();
      if (done || !c || !a || !m.contains(a)) return;
      if (isSafe(a)) { if (!initial) done = true; return; } // already there (23), or handed over
      if (!initial) initial = a;
      // the player moved, or Steam insists; back on the first place later than Steam would take it: the player's choice
      if (input || moved || a !== initial || gaveTo >= 2 || (gaveTo && Date.now() - handedAt > RS.RETAKE_MS)) { done = true; return; }
      gaveTo++;
      handedAt = Date.now();
      c.focus({ preventScroll: true } as any);
    };
    // where the focus lands is read when it lands, so a pad press before the hand-over counts as the player's move
    const onIn = (ev: Event) => {
      const x = ev.target as Element;
      if (done || !x || !m.contains(x)) return;
      if (isSafe(x)) { if (!initial) done = true; return; } // Steam opened on it (23): any later move is the player's
      if (!initial) initial = x;
      else if (x !== initial) moved = true;
      ids.push(w.setTimeout(settle, 0));
    };
    const acted = () => { input = true; };
    PLAYER_INPUT.forEach((k) => d.addEventListener(k, acted, true));
    d.addEventListener("focusin", onIn, true);
    [0, 60, 200, 400].forEach((ms) => ids.push(w.setTimeout(settle, ms)));
    const end = w.setTimeout(() => { done = true; }, 1500);
    return () => {
      ids.forEach((i) => w.clearTimeout(i)); w.clearTimeout(end);
      PLAYER_INPUT.forEach((k) => d.removeEventListener(k, acted, true));
      d.removeEventListener("focusin", onIn, true);
    };
  }, []);
  return root;
}
// drawn inside the button: Steam's own DialogButton rules hide ::before content (V3)
const Lock = () => (
  <span className="aa-rs-lock" aria-hidden="true">
    <svg viewBox="0 0 12 12"><path d="M3 5V3.6a3 3 0 0 1 6 0V5h.5c.55 0 1 .45 1 1v4.5c0 .55-.45 1-1 1h-7c-.55 0-1-.45-1-1V6c0-.55.45-1 1-1H3Zm1.4 0h3.2V3.6a1.6 1.6 0 0 0-3.2 0V5Z" /></svg>
  </span>
);
const Pair = ({ k, v }: { k: any; v: any }) => (
  <>
    <span>{k}</span>{" "}<b>{v}</b>
  </>
);

/** What the end check reads, in the dialog's own document */
function measureEnd(box: HTMLElement | null): RS.EndMetrics | null {
  const foot = box?.querySelector(".aa-rs-end") as HTMLElement | null;
  const win = box?.ownerDocument?.defaultView;
  if (!box || !foot || !win) return null;
  const cs = win.getComputedStyle(box);
  const r = (e: Element) => { const b = e.getBoundingClientRect(); return { top: b.top, bottom: b.bottom, height: b.height }; };
  // the dialog's own containers (Steam's modal can scroll too): what they clip doesn't show
  let clip: { top: number; bottom: number } | undefined;
  for (let a = box.parentElement; a && a !== box.ownerDocument.documentElement; a = a.parentElement) {
    const o = win.getComputedStyle(a);
    if (/(auto|scroll|hidden|clip)/.test(o.overflowY + o.overflow)) {
      const b = a.getBoundingClientRect();
      clip = { top: Math.max(clip?.top ?? -Infinity, b.top), bottom: Math.min(clip?.bottom ?? Infinity, b.bottom) };
    }
  }
  return { foot: r(foot), box: r(box), viewport: { height: win.innerHeight, bottom: win.innerHeight - RS.STEAM_BAR_PX }, clip,
    styled: (cs.overflowY === "auto" || cs.overflowY === "scroll") && cs.maxHeight !== "none" && cs.display !== "none" };
}

// ----- a dialog whose body scrolls (pad, touch or wheel): every part is a stop, the first one takes the focus (so the
// start is what shows), and the buttons are only at the end. `end` turns true once the last part (.aa-rs-end) was really
// on screen inside a styled box of bounded height, with the scrolling stopped (SETTLE_MS without moving, then two
// samples SAMPLE_MS apart that agree): a fling or bounce that only passes the end unlocks nothing. Once seen it stays
// seen, so scrolling back up never takes the button away. seen() lets a handler check it before acting.
export function useEnd() {
  const box = useRef<HTMLDivElement>(null);
  const [end, setEnd] = useState(false);
  const latched = useRef(false);
  const settle = useRef(0);
  const gen = useRef(0); // any movement after the first sample voids its second one
  const sample = () => {
    const el = box.current;
    const w = el?.ownerDocument?.defaultView;
    if (latched.current || !el || !w) return;
    const a = measureEnd(el), sa = el.scrollTop, g = gen.current;
    if (!RS.endSeen(a)) return;
    w.setTimeout(() => {
      if (latched.current || box.current !== el || gen.current !== g) return;
      if (RS.endSettled(a, measureEnd(el), sa, el.scrollTop)) {
        latched.current = true;
        hold(el.scrollTop);
        setEnd(true);
      } else check(); // still moving: wait for it to stop again
    }, RS.SAMPLE_MS);
  };
  // Unlocking re-renders the buttons, and Steam then scrolls the element holding the document's focus back into view:
  // after a touch read that is still the first part, so the box jumped to the start (V3). For HOLD_MS the box keeps the
  // reader's position, unless the reader touched (or keeps a finger moving), wheeled, clicked, pressed a key or a pad
  // button, or the pad moved the focus. The
  // focus itself is never moved (not to the button that spends either). Listeners sit on the document, so they hold
  // whatever node React keeps for the box.
  const hold = (pos: number) => {
    const d = box.current?.ownerDocument;
    const w = d?.defaultView;
    if (!d || !w) return;
    const focusKey = () => {
      const m = box.current?.closest(".aa-rs-modal");
      const a = d.activeElement?.closest?.(".aa-rs-stop, button, .DialogButton");
      return m && a ? Array.prototype.indexOf.call(m.querySelectorAll(".aa-rs-stop, button, .DialogButton"), a) : -1;
    };
    const h = { at: Date.now(), pos, focus: focusKey() };
    let input = false;
    const acted = () => { input = true; };
    const keep = (ev: Event) => {
      const el = box.current;
      if (!el || ev.target !== el) return;
      const to = RS.holdPosition(h, { t: Date.now(), pos: el.scrollTop, focus: focusKey(), input });
      if (to != null) el.scrollTop = to;
    };
    // a finger already down when it unlocks only sends moves; Steam's pad buttons arrive as vgp_onbuttondown
    const IN = ["touchstart", "touchmove", "wheel", "pointerdown", "pointermove", "keydown", "vgp_onbuttondown"];
    IN.forEach((k) => d.addEventListener(k, acted, true));
    d.addEventListener("scroll", keep, true);
    w.setTimeout(() => {
      IN.forEach((k) => d.removeEventListener(k, acted, true));
      d.removeEventListener("scroll", keep, true);
    }, RS.HOLD_MS + 50);
  };
  // every scroll, focus move, resize or layout change restarts the wait
  const check = () => {
    if (latched.current) return true;
    gen.current++;
    const w = box.current?.ownerDocument?.defaultView || window;
    w.clearTimeout(settle.current);
    settle.current = w.setTimeout(sample, RS.SETTLE_MS);
    return false;
  };
  // the pad moved the focus and Steam scrolls it into view: measure once that happened
  const later = () => {
    const w = box.current?.ownerDocument?.defaultView || window;
    w.requestAnimationFrame(() => w.setTimeout(check, 60));
  };
  // a handler acts only if the end was seen and the box is still a styled box that fits the screen
  const seen = () => latched.current && RS.boxBounded(measureEnd(box.current));
  // one action at a time, whatever React has rendered yet
  const acting = useRef(false);
  const once = async (f: () => Promise<void>) => {
    if (acting.current || !seen()) return;
    acting.current = true;
    try {
      await f();
    } finally {
      acting.current = false;
    }
  };
  return { box, end, check, later, seen, once };
}
// After a touch or wheel scroll the document's focus (where Steam's pad continues from) can be left on a part that is no
// longer on screen, usually the first: the next pad press went back to the start (V4). Once the box stops, that focus
// moves to the first part fully on screen, without scrolling. Only between parts: a button that holds the focus keeps
// it, and the focus is never given to a button (not to the one that spends either).
function keepFocusOnScreen(el: HTMLElement) {
  const d = el.ownerDocument, w = d.defaultView;
  if (!w) return;
  const a = d.activeElement;
  if (a && el.contains(a) && !a.closest(".aa-rs-stop")) return; // a button: the player's choice
  const r = el.getBoundingClientRect(), bottom = Math.min(r.bottom, w.innerHeight - RS.STEAM_BAR_PX);
  const shown = (x: Element) => { const b = x.getBoundingClientRect(); return b.top >= r.top - 1 && b.bottom <= bottom + 1; };
  const cur = a && el.contains(a) ? a.closest(".aa-rs-stop") : null;
  const seen = (x: Element) => { const b = x.getBoundingClientRect(); return b.bottom > r.top + 1 && b.top < bottom - 1; };
  if (cur && seen(cur)) return; // still (partly) on screen: a tall part, or one the pad just showed
  if (!cur && a && a !== d.body && !el.contains(a)) return; // the focus is elsewhere in the dialog: not ours to move
  const to = Array.prototype.find.call(el.querySelectorAll(".aa-rs-stop"), shown) as HTMLElement | undefined;
  to?.focus({ preventScroll: true } as any);
}
export function Scroll({ e, children }: { e: ReturnType<typeof useEnd>; children: any }) {
  const idle = useRef(0);
  const byHand = useRef(false); // the last thing that moved the box was a finger or a wheel, not the pad
  const onScroll = () => {
    e.check();
    const el = e.box.current, w = el?.ownerDocument?.defaultView;
    if (!el || !w || !byHand.current) return;
    w.clearTimeout(idle.current);
    idle.current = w.setTimeout(() => keepFocusOnScreen(el), RS.FOCUS_IDLE_MS);
  };
  useEffect(() => {
    const el = e.box.current, d = el?.ownerDocument;
    const w = el?.ownerDocument?.defaultView || window;
    const hand = () => { byHand.current = true; };
    const pad = () => { byHand.current = false; w.clearTimeout(idle.current); };
    el?.addEventListener("touchstart", hand, { passive: true });
    el?.addEventListener("wheel", hand, { passive: true });
    d?.addEventListener("keydown", pad, true);
    d?.addEventListener("vgp_onbuttondown", pad, true);
    // what fits never scrolls: check again whenever the dialog's layout changes (Steam's opening animation, fonts,
    // a resize) and for a few seconds after mounting, until the end was seen
    let n = 0, id = 0;
    const tick = () => { if (!e.check() && n++ < 40) id = w.setTimeout(tick, 400); };
    id = w.setTimeout(tick, 80);
    const RO = (w as any).ResizeObserver;
    const ro = RO ? new RO(() => e.check()) : null;
    if (ro && el) { ro.observe(el); if (el.parentElement) ro.observe(el.parentElement); }
    w.addEventListener("resize", e.check);
    return () => {
      w.clearTimeout(id); w.clearTimeout(idle.current); ro?.disconnect(); w.removeEventListener("resize", e.check);
      el?.removeEventListener("touchstart", hand); el?.removeEventListener("wheel", hand);
      d?.removeEventListener("keydown", pad, true); d?.removeEventListener("vgp_onbuttondown", pad, true);
    };
  }, []);
  return (
    <div ref={e.box} className="aa-rs-scroll" style={S_SCROLL} onScroll={onScroll}>
      {children}
    </div>
  );
}
export const Stop = ({ first, children, className, onFocus }: { first?: boolean; children: any; className?: string; onFocus?: () => void }) => (
  <Focusable className={"aa-rs-stop " + (className || "")} preferredFocus={first} onActivate={() => {}}
    onGamepadFocus={onFocus} noFocusRing={false}>
    {children}
  </Focusable>
);

// ----- 04/15: the consent notice. Activar is reachable only after every section; "Ahora no" and B close it
export function ConsentModal({ version, readOnly, closeModal, onDone }: {
  version: number; readOnly?: boolean; closeModal?: () => void; onDone?: () => void;
}) {
  const e = useEnd();
  const [busy, setBusy] = useState(false);
  // never by a box without height, styles or that runs off the screen; never twice at once
  const turnOn = () => e.once(async () => {
    setBusy(true);
    const r = await setResearch(true, version).catch((e) => ({ ok: false, error: String(e) }));
    setBusy(false);
    if (!r.ok) {
      toast(t("rs.toast.failed" as any, { error: (r as any).error || "" }));
      return;
    }
    toast(t("rs.toast.on" as any));
    closeModal?.();
    onDone?.();
    changed(null, { mutated: true, state: RS.asSettings(r) });
  });
  return (
    <ModalRoot closeModal={closeModal} onCancel={closeModal}>
      <ModalBody>
        <div className="aa-rs-mt">{t("rs.consent.title" as any)}</div>
        <Scroll e={e}>
          <Stop first onFocus={e.later}>
            <div className="aa-rs-lead">{t("rs.consent.lead" as any)}</div>
          </Stop>
          {RS.CONSENT_SECTIONS.map((s) => (
            <Stop key={s} onFocus={e.later}>
              <span className="aa-rs-sk">{t(`rs.consent.${s}.k` as any)}</span>
              <div>{t(`rs.consent.${s}.v` as any)}</div>
            </Stop>
          ))}
          <Stop onFocus={e.later}>
            <div className="aa-rs-small aa-rs-end">{t("rs.consent.foot" as any)}</div>
          </Stop>
          {readOnly ? (
            <DialogButton className="aa-secondary" onClick={closeModal}>{t("rs.consent.close" as any)}</DialogButton>
          ) : (
            <Btns>
              <DialogButton className="aa-secondary" onClick={closeModal}>{t("rs.consent.notNow" as any)}</DialogButton>
              <DialogButton className={"aa-primary" + (e.end ? "" : " aa-rs-locked")} disabled={!e.end || busy}
                aria-disabled={!e.end || busy} onClick={turnOn}>
                {!e.end && <Lock />}
                {t("rs.consent.turnOn" as any)}
              </DialogButton>
            </Btns>
          )}
        </Scroll>
        {!e.end && (
          <div className="aa-rs-more" style={S_MORE}>{t((readOnly ? "rs.consent.readAllRo" : "rs.consent.readAll") as any)}</div>
        )}
      </ModalBody>
    </ModalRoot>
  );
}

// ----- 06: turn off, optionally deleting the proposals; Cancel takes the focus
export function RevokeModal({ proposals, closeModal, onDone }: { proposals: number; closeModal?: () => void; onDone?: () => void }) {
  const [also, setAlso] = useState(false);
  const [busy, setBusy] = useState(false);
  const off = async () => {
    setBusy(true);
    const r = await setResearch(false, 0).catch((e) => ({ ok: false, error: String(e) }));
    if (r.ok && also) await doDelete(); // its own message says what was deleted
    else toast(r.ok ? t("rs.toast.off" as any) : t("rs.toast.failed" as any, { error: (r as any).error || "" }));
    setBusy(false);
    closeModal?.();
    onDone?.();
    // turned off: the answer is the new state, unless proposals were deleted after it (then it is reread)
    changed(null, { mutated: true, state: r.ok && !also ? RS.asSettings(r) : null });
  };
  const root = useFirstFocus();
  return (
    <ModalRoot closeModal={closeModal} onCancel={closeModal}>
      <ModalBody root={root}>
        <div className="aa-rs-mt">{t("rs.revoke.title" as any)}</div>
        <div className="aa-rs-lead">{t("rs.revoke.body" as any)}</div>
        {proposals > 0 && (
          <ToggleField label={t("rs.revoke.alsoDelete" as any)} description={t("rs.revoke.alsoDeleteDesc" as any)}
            checked={also} onChange={setAlso} />
        )}
        <div className="aa-rs-small">{t("rs.revoke.sent" as any)}</div>
        <Btns first>
          <DialogButton className="aa-secondary aa-rs-safe" preferredFocus onClick={closeModal}>{t("common.cancel")}</DialogButton>
          <DialogButton className="aa-primary" disabled={busy} onClick={off}>{t("rs.revoke.ok" as any)}</DialogButton>
        </Btns>
      </ModalBody>
    </ModalRoot>
  );
}

async function doDelete() {
  const r = await deleteAll().catch((e) => ({ ok: false, error: String(e) }) as any);
  outcomes.clear();
  if (r.ok) toast(t("rs.toast.deleted" as any, { n: r.games ?? 0 }));
  else if (r.failed?.length) toast(t("rs.toast.deleteFailed" as any, { ids: r.failed.join(", ") }));
  else toast(t("rs.toast.failed" as any, { error: r.error || r.code || "" }));
  changed(null, { mutated: true });
}

// ----- 23 and the per-game discard: Cancel takes the focus
export function ConfirmDelete({ title, body, closeModal, onOK }: { title: string; body: string; closeModal?: () => void; onOK: () => Promise<void> }) {
  const [busy, setBusy] = useState(false);
  const root = useFirstFocus();
  return (
    <ModalRoot closeModal={closeModal} onCancel={closeModal}>
      <ModalBody root={root}>
        <div className="aa-rs-mt">{title}</div>
        <div className="aa-rs-lead">{body}</div>
        <Btns first>
          <DialogButton className="aa-secondary aa-rs-safe" preferredFocus onClick={closeModal}>{t("common.cancel")}</DialogButton>
          <DialogButton className="aa-primary" disabled={busy} onClick={async () => {
              setBusy(true);
              try {
                await onOK();
              } finally {
                setBusy(false);
                closeModal?.();
              }
            }}>
            {t("rs.delete.ok" as any)}
          </DialogButton>
        </Btns>
      </ModalBody>
    </ModalRoot>
  );
}

// ----- 27: every value that would be sent; the research starts only from the end of the list
export function PreviewModal({ appid, whose, game, device, p, closeModal, onStarted }: {
  appid: number; whose?: string; game: string; device: string; p: RS.Preview; closeModal?: () => void; onStarted?: () => void;
}) {
  const v = RS.previewView(p, device);
  const [busy, setBusy] = useState(false);
  const e = useEnd();
  // every value passed through the screen up to the note at the end before anything is sent; never twice at once
  const go = () => e.once(async () => {
    setBusy(true);
    const r = await ask<{ ok: boolean; keys?: number }>(whose, "research_game", appid, game, p.digest || "");
    setBusy(false);
    closeModal?.();
    if (r.ok) {
      toast(t("rs.toast.started" as any, { game, n: r.keys ?? 0 }));
    } else if (RS.startError(r.code ?? undefined) === "changed") {
      outcomes.set(appid, { ok: false, code: "changed" });
    } else {
      toast(r.code === "outside" ? r.error ?? "" : t("rs.toast.failed" as any, { error: r.error || r.code || "" }));
    }
    changed(appid, { mutated: true });
    onStarted?.();
  });
  return (
    <ModalRoot closeModal={closeModal} onCancel={closeModal}>
      <ModalBody>
        <div className="aa-rs-mt">{t("rs.pv.title" as any)}</div>
        <Scroll e={e}>
          {!v.ok ? (
            <Stop first><div className="aa-rs-lead aa-rs-end">{rt(v.error)}</div></Stop>
          ) : (
            <>
              <Stop first onFocus={e.later}>
                <div className="aa-rs-mkv" style={S_KV}>
                  <Pair k={t("rs.pv.game" as any)} v={rt(v.game)} />
                  <Pair k={t("rs.pv.device" as any)} v={rt(v.device)} />
                </div>
                {v.shortcut && <div className="aa-rs-small">{t("rs.pv.shortcut" as any)}</div>}
              </Stop>
              <div className="aa-rs-sk">{rt(v.head)}</div>
              {v.rows.length === 0 && <div className="aa-note">{t("rs.pv.empty" as any)}</div>}
              {v.rows.map(([k, val], i) => (
                <Stop key={i} className="aa-rs-row" onFocus={e.later}>
                  <div style={S_ROW}><Pair k={k} v={val} /></div>
                </Stop>
              ))}
              <Stop onFocus={e.later}><div className="aa-rs-small aa-rs-end">{rt(v.note)}</div></Stop>
            </>
          )}
          {/* Back first, like Not now in 04: the pad's next step from the note is never the button that spends (V4) */}
          <Btns>
            <DialogButton className="aa-secondary aa-rs-main" onClick={closeModal}>{t("rs.pv.back" as any)}</DialogButton>
            {v.ok && v.canResearch && (
              <DialogButton className={"aa-secondary" + (e.end ? "" : " aa-rs-locked")} disabled={busy || !e.end}
                aria-disabled={busy || !e.end} onClick={go}>
                {!e.end && <Lock />}
                {t("rs.pv.research" as any, { game })}
              </DialogButton>
            )}
          </Btns>
        </Scroll>
        {v.ok && !e.end && v.rows.length > 0 && (
          <div className="aa-rs-more" style={S_MORE}>{t("rs.pv.more" as any, { n: v.rows.length, game })}</div>
        )}
      </ModalBody>
    </ModalRoot>
  );
}

async function openPreview(appid: number, whose: string | undefined, game: string, device: string, reload: () => void, here: () => () => boolean) {
  const still = here();
  const p = await readsOf(look, whose)<RS.Preview>("research_preview")(appid, game)
    .catch((e) => (e instanceof Another ? null : ({ ok: false, error: String(e) }) as RS.Preview));
  if (!p) return reload(); // what it would send is another game's by now
  if (!still()) return; // it took a while: it would open over another game, or with the menu closed
  showModal(<PreviewModal appid={appid} whose={whose} game={game} device={device} p={p} onStarted={reload} />);
}

// ----- the game's card on Optimize
export function ResearchCard({ appid, whose, game, device, research, applied, busyName, reload, here }: {
  appid: number; whose?: string; game: string; device: string; research: RS.GameResearch | null | undefined; applied: boolean;
  busyName: string; reload: () => void;
  /** As something's asked for: gives whether the panel is still on that game, and hasn't left it nor been closed since */
  here: () => () => boolean;
}) {
  // Redraws on research changes; the game's data is reloaded once per event by the panel (index.tsx), not here
  useResearchChanges(() => {}, [appid]);
  const now = useNow(RS.ticks(research));
  const [busy, setBusy] = useState(false);
  const c = RS.gameCard(research ?? null, outcomes.get(appid) ?? null, now, applied, busyName);
  if (!c) return null;
  const on = async (id: string) => {
    if (id === "preview") return openPreview(appid, whose, game, device, reload, here);
    if (id === "table") return document.getElementById("aa-gfx-card")?.scrollIntoView({ behavior: "smooth", block: "start" });
    if (id === "cancel") {
      setBusy(true);
      const r = await ask<{ ok: boolean }>(whose, "cancel_research", appid);
      setBusy(false);
      if (r.code === "outside") toast(r.error ?? "");
      changed(appid, { mutated: true });
      return reload();
    }
    if (id === "discard") {
      return showModal(
        <ConfirmDelete title={t("rs.discard.title" as any)} body={t("rs.discard.body" as any, { game })}
          onOK={async () => {
            const r = await ask<{ ok: boolean }>(whose, "discard_research", appid);
            toast(r.ok ? t("rs.toast.discarded" as any) : r.code === "outside" ? r.error ?? "" : t("rs.toast.failed" as any, { error: (r as any).error || r.code || "" }));
            if (r.ok) outcomes.delete(appid);
            changed(null, { mutated: true });
            reload();
          }} />
      );
    }
  };
  return <CardView c={c} on={on} busy={busy} />;
}

// ----- Advanced settings, folded at the end of "Your games"
export function AdvancedSettings() {
  const [open, setOpen] = useState(false);
  const [s, setS] = useState<RS.Settings | null>(null);
  const [phase, setPhase] = useState<RS.AdvPhase>("loading");
  const [lu, setLu] = useState<{ present: boolean; entries: number; licence: boolean } | null>(null);
  const seq = useRef(RS.latest());
  const root = useRef<HTMLDivElement>(null);
  const waitRow = useRef<HTMLDivElement>(null);
  const shown = useRef<RS.Settings | null>(null); // the state the card shows now (a failed refresh keeps it)
  shown.current = phase === "ready" ? s : null;
  const handOver = useRef(false); // the pad is on a row that is about to go: give it the first option once drawn
  // after a write of this console the state shown is void until an answer confirms the new one; a later refresh (the
  // second notice of the same write, a research event) never clears it
  const stale = useRef(false);
  const toWait = useRef(false); // the waiting row takes the pad when it is drawn (Retry pressed, or a write voided the card)
  // V5: opening used to render nothing until the backend answered, so an immediate DOWN left the section and the
  // card then appeared above the focus. Now a focusable row holds the place; the card comes only from this opening's
  // own answer (never one from before, never a late one), and an error or a backend that never answers ends in Retry.
  // Whether the pad is on a row the answer removes (the waiting row, Retry, "Close this notice"): then nobody moved
  // since, and the hand-over is decided now. Steam's mark or the document's focus, which follow each other.
  const onLeaving = () => {
    const m = root.current, d = m?.ownerDocument, a = d?.activeElement;
    if (!m || !d || !m.getClientRects().length) return false; // the panel is hidden: nothing is handed over
    const at = (m.querySelector(".gpfocus") as HTMLElement | null) ?? (a && m.contains(a) ? (a as HTMLElement) : null);
    return !!at?.closest(".aa-rs-wait, .aa-rs-fail, .aa-rs-leaves");
  };
  const load = (fresh: boolean) => {
    const k = seq.current.begin(); // a slower, older answer never overwrites a newer one
    if (fresh) { setS(null); setPhase("loading"); }
    RS.withTimeout(getSettings(), RS.LOAD_TIMEOUT_MS)
      .then((r) => { if (!seq.current.fresh(k)) return; stale.current = false; if (onLeaving()) handOver.current = true; setS(r); setPhase("ready"); })
      .catch(() => {
        if (!seq.current.fresh(k)) return;
        // a harmless refresh that fails keeps the card it had (and the player's focus); never one voided by a write
        if (!fresh && shown.current && !stale.current) return;
        if (onLeaving()) handOver.current = true;
        setS(null);
        setPhase("failed");
      });
    getInstall().then((r) => seq.current.fresh(k) && setLu(r.ludusavi)).catch(() => {});
  };
  // opening starts empty in the same press, so no card from an earlier opening is ever drawn, not even once
  const toggle = () => {
    if (!open) { setS(null); setPhase("loading"); }
    setOpen(!open);
  };
  useEffect(() => {
    if (open) load(true); // every time it opens: never a running count, proposals or a notice from before
    else { seq.current.begin(); stale.current = false; toWait.current = false; handOver.current = false; } // closed: whatever is on its way is dropped
  }, [open]);
  // a write of this console changed the state: its own answer, when it carries the whole state, is the new state;
  // otherwise nothing from before stays pressable: the waiting row (with the pad, if it was on the card) until the
  // state is read again, Retry if that fails
  const onCard = () => {
    const m = root.current, d = m?.ownerDocument, a = d?.activeElement;
    const at = (m?.querySelector(".gpfocus") as HTMLElement | null) ?? (a && m?.contains(a) ? (a as HTMLElement) : null);
    return !!at?.closest(".aa-rs, .aa-rs-wait, .aa-rs-fail");
  };
  const invalidate = (state?: RS.Settings | null) => {
    if (!open) { stale.current = false; return; } // closed: the next opening reads it anyway
    if (state) {
      seq.current.begin(); // any read still on its way is older than this answer
      stale.current = false;
      toWait.current = false; // the card comes back at once: no waiting row to give the pad to
      if (onCard()) handOver.current = true; // the card is redrawn under the pad: its first option takes it
      setS(state);
      setPhase("ready");
      return;
    }
    stale.current = true;
    if (onCard()) toWait.current = true;
    load(true);
  };
  useResearchChanges((_a, c) => {
    if (!open) return;
    if (c.mutated) invalidate(c.state);
    else load(false); // an event: the card stays until the new state replaces it
  }, [open]);
  // the hand-over: decided when the answer arrived; once the card (or Retry) replaces that row, its first option takes
  // the focus, and keeps it for a moment if Steam re-picks a neighbour of the row that went away, unless the player
  // pressed something meanwhile. Otherwise nothing is focused for the player.
  useEffect(() => {
    const m = root.current, d = m?.ownerDocument;
    if (phase === "loading") {
      // Retry was pressed: the waiting row takes its place, and the focus with it (the player asked, nothing moved)
      if (toWait.current) { toWait.current = false; waitRow.current?.focus(); }
      return;
    }
    if (!handOver.current || !m || !d) return;
    handOver.current = false;
    const first = (m.querySelector(".aa-rs-first") ?? m.querySelector(".aa-rs-fold")) as HTMLElement | null;
    if (!first) return;
    first.focus();
    let acted = false;
    const act = () => { acted = true; };
    PLAYER_INPUT.forEach((e) => d.addEventListener(e, act, true));
    const again = () => { if (!acted && first.isConnected && d.activeElement !== first) first.focus(); };
    const ids = [0, 60, 200].map((ms) => setTimeout(again, ms));
    const end = setTimeout(() => PLAYER_INPUT.forEach((e) => d.removeEventListener(e, act, true)), 260);
    return () => { ids.forEach(clearTimeout); clearTimeout(end); PLAYER_INPUT.forEach((e) => d.removeEventListener(e, act, true)); };
  }, [phase, s]);
  const retry = () => {
    toWait.current = true;
    load(true);
  };
  const date = (secs: number) => new Date(secs * 1000).toLocaleString(undefined, { day: "numeric", month: "short", hour: "2-digit", minute: "2-digit" });
  const c = RS.settingsCard(s, date);
  const idx = RS.indexRow(lu);
  const on = async (id: string) => {
    if (!s) return;
    if (id === "about") return showModal(<ConsentModal version={s.consent_version} readOnly />);
    if (id === "turnOn") return showModal(<ConsentModal version={s.consent_version} onDone={() => invalidate()} />);
    if (id === "turnOff") return showModal(<RevokeModal proposals={s.proposals} onDone={() => invalidate()} />);
    if (id === "closeNotice") {
      // its answer is the state only for this opening: a newer load or a closed section drops it
      const k = seq.current.begin();
      return closeNotice()
        .then((r) => { if (!seq.current.fresh(k)) return; if (onLeaving()) handOver.current = true; setS(r); setPhase("ready"); })
        .catch(() => load(false));
    }
    if (id === "delete") {
      return showModal(
        <ConfirmDelete title={t("rs.delete.title" as any)} body={t("rs.delete.body" as any, { n: s.proposals })}
          onOK={async () => {
            await doDelete();
            invalidate();
          }} />
      );
    }
  };
  return (
    <div className="aa-card aa-pane" ref={root}>
      <Focusable className="aa-rs-fold" onActivate={toggle} onClick={toggle}>
        <b>{t("rs.advanced" as any)}</b>
        <span>{open ? "⌃" : "⌄"}</span>
      </Focusable>
      {open && phase === "ready" && c && <CardView c={c} on={on} />}
      {open && phase === "loading" && (
        <Focusable className="aa-rs-wait" ref={waitRow as any} onActivate={() => {}}>
          <span className="aa-rs-small">{t("rs.loading" as any)}</span>
        </Focusable>
      )}
      {open && phase === "failed" && (
        <div className="aa-rs-fail">
          <div className="aa-rs-small">{t("rs.loadFailed" as any)}</div>
          <DialogButton className="aa-secondary aa-rs-first" onClick={retry}>{t("rs.loadRetry" as any)}</DialogButton>
        </div>
      )}
      {open && idx && (
        <>
          <div className="aa-rs-idx">
            <span>
              {rt(idx.name)}
              <br />
              <span className="aa-rs-small">{rt(idx.detail)}</span>
            </span>
            <span className={`aa-rs-chip aa-rs-chip-${idx.chip.tone}`}>{rt(idx.chip.t)}</span>
          </div>
          {idx.note && <div className="aa-rs-small">{rt(idx.note)}</div>}
        </>
      )}
    </div>
  );
}

export const RS_CSS = `
.aa-rs{display:flex;flex-direction:column;gap:8px}
.aa-rs-info{box-shadow:inset 0 0 0 1px rgba(26,159,255,.45)}
.aa-rs-warn{box-shadow:inset 0 0 0 1px rgba(255,183,77,.55)}
.aa-rs-h{display:flex;flex-wrap:wrap;gap:6px;align-items:center;font-size:13px;font-weight:700;color:#e8ebef}
.aa-rs-chip{font-size:11px;font-weight:600;padding:2px 8px;border-radius:999px;white-space:nowrap}
.aa-rs-chip-muted{background:#2a2f38;color:#aeb5bd;box-shadow:inset 0 0 0 1px #4a515c}
.aa-rs-chip-ok{background:#17322a;color:#6fdcae}
.aa-rs-chip-warn{background:#3a2a18;color:#f0b35a}
.aa-rs-chip-info{background:#16334d;color:#8cc8ff}
.aa-rs-chip-ai{background:#2d2440;color:#c9b3ff}
.aa-rs-kv{display:grid;grid-template-columns:auto 1fr;gap:5px 10px;font-size:13px}
.aa-rs-kv b{text-align:right;font-weight:600}
.aa-rs-box{border-radius:8px;padding:9px 10px;font-size:12px;line-height:1.45;color:#b9c0c8;background:rgba(0,0,0,.22)}
.aa-rs-box-info{box-shadow:inset 0 0 0 1px rgba(26,159,255,.45)}
.aa-rs-box-warn{box-shadow:inset 0 0 0 1px rgba(255,183,77,.55)}
.aa-rs-small{font-size:11.5px;line-height:1.4;color:#8b929a}
.aa-rs-fold{display:flex;justify-content:space-between;align-items:center;padding:6px 4px;border-radius:6px;font-size:13px}
.aa-rs-fold.gpfocus{background:rgba(255,255,255,.12)}
.aa-rs-wait{padding:6px 4px;border-radius:6px}
.aa-rs-wait.gpfocus{background:rgba(255,255,255,.08)}
.aa-rs-fail{display:flex;flex-direction:column;gap:6px}
.aa-rs-idx{display:flex;justify-content:space-between;align-items:center;gap:10px;font-size:13px;padding-top:6px;border-top:1px solid rgba(255,255,255,.06)}
.aa-rs-ai{font-size:10px;font-weight:700;padding:1px 6px;border-radius:999px;background:#2d2440;color:#c9b3ff;margin-left:6px}
`;
