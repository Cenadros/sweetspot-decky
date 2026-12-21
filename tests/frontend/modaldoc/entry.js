// Separate-document regression for the U3 dialogs: the parent page holds the panel's CSS (CSS + RS_CSS) like the QAM;
// the dialog is rendered into an iframe's own document with no panel stylesheet, like Steam's showModal in the main
// window. The iframe has the viewport size under test.
import { createElement as h, __begin, __effects } from "./stubs/react.js";
import { ConsentModal, RevokeModal, PreviewModal, ConfirmDelete, RS_CSS } from "./out/researchui.js";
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
#steam-bar{position:fixed;left:0;right:0;bottom:0;height:40px;z-index:50;background:#16191f}
</style></head><body><div class="steam-modal" id="root"></div><div id="steam-bar"></div></body></html>`);
doc.close();
window.__doc = doc;

const calls = (window.__calls = []);
const PV = JSON.parse(Q.get("pv") || "null");
window.__api = (name, args) => {
  calls.push(name);
  if (name === "set_research") return Promise.resolve({ ok: true, enabled: true });
  if (name === "research_game") return Promise.resolve({ ok: true, keys: 12 });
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
const modal = () => kind === "consent" ? h(ConsentModal, { version: 1, readOnly: Q.get("ro") === "1" })
  : kind === "revoke" ? h(RevokeModal, { proposals: 2 })
  : kind === "delete" ? h(ConfirmDelete, { title: t("rs.delete.title"), body: t("rs.delete.body", { n: 2 }), onOK: async () => { calls.push("delete_research_results"); } })
  : h(PreviewModal, { appid: 1999907, game: "Lumen Drift", device: "ROG Ally X", p: PV });
window.__render = () => {
  handlers.length = 0;
  window.__gfh = [];
  __begin();
  const box0 = doc.querySelector(".aa-rs-scroll"), keep = box0 ? box0.scrollTop : 0;
  const focusIdx = [...doc.querySelectorAll("[data-stop], button")].findIndex((e) => e.classList.contains("gpfocus"));
  root.replaceChildren(dom(modal()));
  const box = doc.querySelector(".aa-rs-scroll");
  if (box) box.scrollTop = keep; // a real React keeps the node and its scroll
  if (focusIdx >= 0) [...doc.querySelectorAll("[data-stop], button")][focusIdx]?.classList.add("gpfocus");
  __effects();
};
// the handler of a button, called directly (what a stale click or a scripted press would do)
window.__press = (text) => {
  const el = [...doc.querySelectorAll("[data-h]")].reverse().find((e) => e.textContent.trim().startsWith(text));
  if (!el) return "missing";
  handlers[+el.dataset.h]();
  return "called";
};
// the pad: focus moves to the next stop or button and Steam scrolls it into view, then onGamepadFocus fires
window.__padDown = () => {
  const all = [...doc.querySelectorAll("[data-stop], button")];
  const i = all.findIndex((e) => e.classList.contains("gpfocus"));
  const next = all[Math.min(i + 1, all.length - 1)];
  all.forEach((e) => e.classList.remove("gpfocus"));
  next.classList.add("gpfocus");
  next.scrollIntoView({ block: "nearest" });
  if (next.dataset.gf != null) window.__gfh[+next.dataset.gf]?.();
  return next.textContent.trim().slice(0, 40);
};
window.__render();
const first = doc.querySelector("[data-pf='1']");
first?.classList.add("gpfocus");
document.title = "READY";
