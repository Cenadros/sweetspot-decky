// Separate-document regression for the U3 dialogs: the parent page holds the panel's CSS (CSS + RS_CSS) like the QAM;
// the dialog is rendered into an iframe's own document with no panel stylesheet, like Steam's showModal in the main
// window. The iframe has the viewport size under test.
import { createElement as h, __begin, __effects, __newTree } from "./stubs/react.js";
import { ConsentModal, RevokeModal, PreviewModal, ConfirmDelete, AdvancedSettings, RS_CSS } from "./out/researchui.js";
import * as RU from "./out/researchui.js"; // researchChanged, where it exists
import * as DG from "./out/diagnosisui.js";
import { DialogButton } from "./stubs/decky-ui.js";
import { t } from "./out/i18n/index.js";
import { CSS } from "./out/index.js";

const Q = new URLSearchParams(location.search);
const kind = Q.get("kind"), W = +Q.get("w"), H = +Q.get("h");
window.__steamDisabled = Q.get("steam") === "1";
document.head.insertAdjacentHTML("beforeend", `<style>${CSS + RS_CSS}</style>`);
const frame = document.createElement("iframe");
frame.style.cssText = `width:${W}px;height:${H}px;border:0;display:block`;
document.body.style.margin = "0";
document.body.appendChild(frame);
const doc = frame.contentDocument;
doc.open();
// Steam's own look for a dialog: dark page, its DialogButton style (not SweetSpot's), its 40 px bottom bar drawn over
// everything (MENU / SELECT, BACK); nothing from the panel
doc.write(`<!doctype html><html><head><meta charset="utf-8"><style>
body{margin:0;background:#0e141b;font-family:"Motiva Sans",Arial,sans-serif;color:#dcdedf}
.steam-modal{position:absolute;left:50%;top:50%;transform:translate(-50%,-50%);width:min(600px,calc(100vw - 32px));
  max-height:calc(100vh - 24px);overflow:auto;box-sizing:border-box;background:#23262e;border-radius:6px;padding:18px 22px}
.DialogButton{background:#3d4450;color:#fff;border:0;border-radius:3px;padding:9px 12px;font-size:14px;width:100%}
.DialogButton.gpfocus{background:#fff;color:#0e141b}
button.steamx.DialogButton::before,button.steamx.DialogButton:enabled::before{content:none}
#steam-bar{position:fixed;left:0;right:0;bottom:0;height:40px;z-index:50;background:#16191f}
</style></head><body><div class="steam-modal" id="root"></div><div id="steam-bar"></div></body></html>`);
doc.close();
window.__doc = doc;

const calls = (window.__calls = []);
// A made-up clipboard (&cb=ok, no, hang or none), only in the dialog's own window: the panel's is never the one to use
const CB = Q.get("cb");
if (CB) {
  const put = (w, clipboard) => Object.defineProperty(w.navigator, "clipboard", { configurable: true, value: clipboard });
  window.__copied = [];
  put(window, { writeText: async () => { calls.push("the panel's clipboard"); } });
  put(frame.contentWindow, CB === "none" ? undefined : { writeText: (x) => { window.__copied.push(x); return CB === "ok" ? Promise.resolve() : CB === "no" ? Promise.reject(new Error("bench")) : new Promise(() => {}); } });
}
const PV = JSON.parse(Q.get("pv") || "null");
// Advanced settings (V5): the research state answers fast, slowly, fails, never, or in a sequence (&adv=…); the
// notice about the old test setting with &legacy=1
const ADV = Q.get("adv") || "fast", LEGACY = Q.get("legacy") === "1";
let nSettings = 0;
const AFTER = Q.get("after") || "";
const after = () => AFTER === "on" ? settings(false, true) : AFTER === "off" ? settings(false) : { ...settings(false), proposals: 0 };
// the bench's dialogs: what each one does once its write succeeded (ConsentModal and RevokeModal: onDone, then the
// change with their answer's state; ConfirmDelete: its own onOK, the real path)
window.__afterWrite = async () => {
  const m = window.__lastModal;
  if (!m) return "no dialog";
  if (AFTER === "del") { await m.props.onOK(); return "onOK"; }
  m.props.onDone?.();
  RU.researchChanged?.(null, { mutated: true, state: after() });
  return "onDone";
};
window.__event = () => RU.researchChanged?.(1999907, {});
const settings = (legacy, on = false) => ({ enabled: on, stale_consent: false, consent_version: 1, provider: "claude",
  provider_name: "Claude Code", provider_available: true, granted_at: null, runs: 0, running: 0, legacy_marker: legacy,
  legacy_notice: legacy, proposals: 2 });
// The one research this dialog may ask for: of its game, on the view it was opened on (src/orders.ts), with what it showed. It's noted as
// "research_game"; anything else that's asked that way (another game, view, order or contents, or not through `order`) is noted as what it is, and refused
const VIEW = { appid: 1999907, whose: "0123456789abcdef", game: "Lumen Drift" };
const RESEARCH = () => [VIEW.appid, VIEW.whose, "research_game", [VIEW.game, PV.digest]];
const later = (ms, v, fail) => new Promise((ok, no) => setTimeout(() => (fail ? no(new Error("bench")) : ok(v)), ms));
// the diagnosis (kind=diagnosis): its button in the panel, and the dialog it opens; the backend answers with &dx= when the bench says so
window.__api = (name, args) => {
  if (name === "diagnosis_preview") { calls.push(name); return new Promise((ok) => { window.__answer = () => ok({ ok: true, text: Q.get("dx") }); }); }
  if (name === "order") {
    const right = JSON.stringify(args) === JSON.stringify(RESEARCH());
    calls.push(right ? "research_game" : `order ${JSON.stringify(args)}`);
    return Promise.resolve(right ? { done: true, out: { ok: true, keys: 12 } } : { done: false, why: "unknown", maybe: false });
  }
  if (name === "research_game") {
    calls.push(`direct research_game ${JSON.stringify(args)}`);
    return Promise.reject(new Error("bench: a research goes through order"));
  }
  calls.push(name);
  if (name === "get_install_info") return Promise.resolve({ ludusavi: { present: true, entries: 10, licence: true } });
  // closing the notice answers the new state after a moment, or fails (&adv=closefail, then the reload fails too)
  // a write that succeeds, then reads that fail (&adv=mut-fail), never answer (mut-hang), or fail once and then give
  // the new state once the bench sets __readsOk (mut-recover); &after= the state the write leaves: on, off or del (proposals deleted)
  if (/^mut-/.test(ADV)) {
    if (name === "set_research") return later(50, { ok: true, ...after() });
    if (name === "delete_research_results") return later(50, { ok: true, games: 2 });
    if (name === "get_research_settings") {
      const n = ++nSettings;
      if (n === 1) return later(0, settings(false, AFTER === "off"));
      if (ADV === "mut-fail") return later(200, null, true);
      if (ADV === "mut-hang") return new Promise(() => {});
      return window.__readsOk ? later(0, after()) : later(200, null, true); // mut-recover: fail until the bench lets them
    }
  }
  if (name === "close_research_notice") return ADV === "closefail" ? later(200, null, true) : later(200, settings(false));
  if (name === "get_research_settings") {
    const n = ++nSettings;
    if (ADV === "closefail") return n === 1 ? later(0, settings(true)) : later(200, null, true);
    if (ADV === "fast") return later(0, settings(LEGACY));
    if (ADV === "slow") return later(1500, settings(LEGACY));
    if (ADV === "fail") return later(300, null, true);
    if (ADV === "hang") return new Promise(() => {});
    if (ADV === "failonce") return n === 1 ? later(300, null, true) : later(0, settings(LEGACY));
    // stale: the first opening shows the notice; the next answer (slow) no longer has it
    if (ADV === "stale") return n === 1 ? later(0, settings(true)) : later(1500, settings(false));
    // late: the first answer arrives after the section was closed and opened again
    if (ADV === "late") return n === 1 ? later(2500, settings(true)) : later(0, settings(false));
  }
  if (name === "set_research") return Promise.resolve({ ok: true, enabled: true });
  return Promise.resolve({ ok: true });
};
const handlers = [];
function dom(node) {
  if (node == null || node === false || node === true) return doc.createTextNode("");
  if (typeof node === "string" || typeof node === "number") return doc.createTextNode(String(node));
  if (Array.isArray(node)) { const f = doc.createDocumentFragment(); node.forEach((n) => f.appendChild(dom(n))); return f; }
  const { type, props } = node;
  if (typeof type === "symbol") return dom(props.children);
  if (typeof type === "function") return dom(type(props));
  const el = doc.createElement(type);
  for (const [k, v] of Object.entries(props)) {
    if (k === "children" || k === "key" || v == null || v === false) continue;
    if (k === "ref") { v.current = el; continue; }
    if (k === "className") el.setAttribute("class", v);
    else if (k === "style" && typeof v === "object") Object.assign(el.style, v);
    else if (k === "onClick") { el.dataset.h = String(handlers.length); handlers.push(v); }
    else if (k === "onScroll") el.addEventListener("scroll", v);
    else if (typeof v !== "function") el.setAttribute(k, v === true ? "" : v);
  }
  if (type === "style") el.textContent = Array.isArray(props.children) ? props.children.join("") : props.children;
  else el.appendChild(dom(props.children));
  return el;
}
const root = doc.getElementById("root");
let opened = null; // the dialog, once it's opened: as Steam's showModal, it's given closeModal
window.__openLast = () => {
  const m = window.__lastModal;
  if (!m) return "no dialog";
  window.__view = m.props.v;
  opened = h(m.type, { ...m.props, closeModal: () => calls.push("closed") });
  __newTree();
  doc.querySelectorAll(".gpfocus").forEach((e) => e.classList.remove("gpfocus"));
  root.replaceChildren();
  window.__render();
  const f = window.__steamFirst();
  f?.classList.add("gpfocus");
  f?.focus({ preventScroll: true });
  return m.type === DG.DiagnosisModal ? "diagnosis" : "another";
};
window.__padB = () => window.__cancel?.();
const modal = () => opened ? opened : kind === "diagnosis" ? h(DG.DiagnosisRow, {}) : kind === "consent" ? h(ConsentModal, { version: 1, readOnly: Q.get("ro") === "1" })
  : kind === "revoke" ? h(RevokeModal, { proposals: Q.has("props") ? +Q.get("props") : 2 })
  : kind === "delete" ? h(ConfirmDelete, { title: t("rs.delete.title"), body: t("rs.delete.body", { n: 2 }), onOK: async () => { calls.push("delete_research_results"); } })
  : kind === "advanced" ? h("div", {}, h(AdvancedSettings, {}), h(DialogButton, { className: "aa-secondary bench-next" }, "Check now"))
  : h(PreviewModal, { ...VIEW, device: "ROG Ally X", p: PV });
const navs = () => [...doc.querySelectorAll("[data-nav]")];
const enabled = () => [...doc.querySelectorAll("button")].map((b) => !(b.hasAttribute("disabled") || b.classList.contains("Disabled")));
window.__render = () => {
  handlers.length = 0;
  window.__gfh = [];
  __begin();
  const box0 = doc.querySelector(".aa-rs-scroll"), keep = box0 ? box0.scrollTop : 0;
  const focusIdx = navs().findIndex((e) => e.classList.contains("gpfocus"));
  const activeIdx = navs().indexOf(doc.activeElement);
  // React keeps a node that stays and drops one that goes: in the panel (whose content changes) the focus follows the
  // same node by what it is, and is lost when it is gone
  // (the section's header keeps its node when only its arrow turns)
  const ident = (e) => e && e !== doc.body ? e.className.replace(/\s*gpfocus\s*/g, " ").trim() + "|" + e.textContent.replace(/[⌃⌄]/g, "").trim() : null;
  const keyActive = ident(doc.activeElement);
  const was = enabled();
  root.replaceChildren(dom(modal()));
  const box = doc.querySelector(".aa-rs-scroll");
  if (box) box.scrollTop = keep; // a real React keeps the node and its scroll
  if (kind === "advanced") {
    const same = keyActive && navs().find((e) => ident(e) === keyActive);
    if (same) { same.focus({ preventScroll: true }); if (focusIdx >= 0) same.classList.add("gpfocus"); }
    else { doc.activeElement?.blur?.(); doc.querySelectorAll(".gpfocus").forEach((e) => e.classList.remove("gpfocus")); }
  } else {
    if (focusIdx >= 0) navs()[focusIdx]?.classList.add("gpfocus");
    if (activeIdx >= 0) navs()[activeIdx]?.focus({ preventScroll: true }); // and the document's focus
  }
  __effects();
  // Steam (V3): when a button becomes enabled, its nav tree changes and Steam scrolls the element that holds the
  // document's focus back into view. After a touch read that is the first part: the box jumps to the start.
  if (window.__steamDisabled && enabled().some((on, i) => on && was[i] === false))
    setTimeout(() => { const a = doc.activeElement; if (a && a !== doc.body) a.scrollIntoView({ block: "nearest" }); window.__jumps = (window.__jumps || 0) + 1; }, 0);
};
// Steam's first focus (V4 on the Ally): the dialog's first focusable in document order, whatever asks for it — 06
// opened on its toggle although the buttons' row below it carried preferredFocus. Inside a row, its first child.
window.__steamFirst = () => {
  let level = root, pick = null;
  for (;;) {
    const kids = [...level.querySelectorAll("[data-nav]")].filter((n) => n !== level && n.parentElement.closest("[data-nav]") === (level === root ? null : level));
    if (!kids.length) break;
    pick = kids[0];
    level = pick;
  }
  return pick;
};
// Steam's pad focus follows the document's (V4: pad and document focus were the same element in every reading) —
// a model, not measured as a cause; and a touch clears the pad focus while the document's stays (V2, V4)
doc.addEventListener("focusin", (ev) => {
  const n = ev.target.closest && ev.target.closest("[data-nav]");
  if (!n) return;
  doc.querySelectorAll(".gpfocus").forEach((e) => e !== n && e.classList.remove("gpfocus"));
  n.classList.add("gpfocus");
}, true);
if (window.__steamDisabled) doc.addEventListener("touchstart", () => doc.querySelectorAll(".gpfocus").forEach((e) => e.classList.remove("gpfocus")), true);
// the handler of a button, called directly (what a stale click or a scripted press would do)
window.__press = (text) => {
  const el = [...doc.querySelectorAll("[data-h]")].reverse().find((e) => e.textContent.trim().startsWith(text));
  if (!el) return "missing";
  handlers[+el.dataset.h]();
  return "called";
};
// the pad: focus moves to the next stop or button and Steam scrolls it into view, then onGamepadFocus fires
// with no pad focus (after a touch) Steam continues from the document's focus (V4: the next part after it)
const padMove = (d) => {
  // Steam's pad buttons as a document event (a model: V3/V4 did not see it on the device); &noev=1 leaves it out
  if (Q.get("noev") !== "1") doc.dispatchEvent(new Event("vgp_onbuttondown"));
  // every leaf the pad can stop on, in document order (a row is not one, its buttons are)
  const all = kind === "advanced" ? [...doc.querySelectorAll("[data-nav]")].filter((e) => !e.querySelector("[data-nav]"))
    : [...doc.querySelectorAll("[data-stop], button, .bm-toggle")];
  let i = all.findIndex((e) => e.classList.contains("gpfocus"));
  if (i < 0) i = all.findIndex((e) => e === doc.activeElement || e.contains(doc.activeElement));
  const next = all[Math.max(0, Math.min(i + d, all.length - 1))];
  all.forEach((e) => e.classList.remove("gpfocus"));
  next.classList.add("gpfocus");
  next.focus({ preventScroll: true });
  next.scrollIntoView({ block: "nearest" });
  if (next.dataset.gf != null) window.__gfh[+next.dataset.gf]?.();
  return next.textContent.trim().slice(0, 40);
};
window.__padDown = () => padMove(1);
// A on whatever holds the focus (the bench calls its handler, like Steam's activation)
window.__padA = () => { const a = doc.activeElement; if (a && a.dataset.h != null) handlers[+a.dataset.h](); return a && a.textContent.trim().slice(0, 30); };
window.__padUp = () => padMove(-1);
window.__render();
// the first focus, by Steam's rule (measured in V3) in both button modes
const first = window.__steamFirst();
first?.classList.add("gpfocus");
first?.focus({ preventScroll: true });
// a player who presses the pad at once (before the dialog could do anything)
for (let k = +(Q.get("pad0") || 0); k > 0; k--) padMove(1);
// a player who goes back up a moment later (06: from Cancel to the toggle)
if (Q.get("back")) setTimeout(() => padMove(-1), +Q.get("back"));
document.title = "READY";
