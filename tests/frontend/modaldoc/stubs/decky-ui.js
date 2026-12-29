import { createElement as h } from "./react.js";
const none = () => null;
// window.__steamDisabled: like Steam's own DialogButton (V2 on the Ally): a disabled button gets the class Disabled and
// no disabled attribute; otherwise the native attribute
// Steam mode also carries Steam's own button class, whose ::before rule hides generated content (V3).
// Every focusable is a nav node (data-nav) that can hold the document's focus, like Steam's.
export const DialogButton = (p) => { const steam = !!window.__steamDisabled && !!p.disabled;
  return h("button", { className: "DialogButton " + (window.__steamDisabled ? "steamx " : "") + (p.className || "") + (steam ? " Disabled" : ""), onClick: p.onClick, "data-pf": p.preferredFocus ? "1" : null, "data-nav": "1", tabindex: "-1", disabled: steam ? null : p.disabled }, p.children); };
export const Focusable = (p) => { const gf = p.onGamepadFocus ? String((window.__gfh = window.__gfh || []).push(p.onGamepadFocus) - 1) : null;
  return h("div", { ref: p.ref, className: p.className, style: p.style, onClick: p.onActivate || p.onClick, "data-pf": p.preferredFocus ? "1" : null, "data-cancel": p.onCancelButton ? "1" : null, "data-gf": gf, "data-stop": /aa-rs-stop/.test(p.className || "") ? "1" : null, "data-nav": "1", tabindex: "-1" }, p.children); };
export const Spinner = () => h("div", { className: "spin" }, "⟳");
export const PanelSection = (p) => h("div", {}, p.children);
export const PanelSectionRow = (p) => h("div", {}, p.children);
// B on a dialog is Steam's: it calls onCancel
export const ModalRoot = (p) => { window.__cancel = p.onCancel; return h("div", {}, p.children); };
export const SliderField = none;
export const ToggleField = (p) => p.label == null ? null : h("div", { className: "bm-toggle", "data-nav": "1", tabindex: "-1" }, h("div", {}, h("div", { className: "bm-tl" }, p.label), p.description ? h("div", { className: "bm-td" }, p.description) : null), h("span", { className: "bm-sw" + (p.checked ? " on" : "") }));
export const ModalRootX = null;
export const ConfirmModal = (p) => h("div", { className: "bm-modal" },
  h("div", { className: "bm-title" }, p.strTitle),
  h("div", { className: "bm-desc" }, p.strDescription),
  h("div", { className: "bm-btns" },
    h("button", { className: "DialogButton bm-cancel", onClick: p.onCancel || (() => {}) }, p.strCancelButtonText),
    h("button", { className: "DialogButton bm-ok" + (p.bOKDisabled ? " bm-dis" : ""), disabled: p.bOKDisabled, onClick: p.onOK }, p.strOKButtonText)));
export const Dropdown = (p) => { const o = (p.rgOptions || []).find((x) => x.data === p.selectedOption) || {}; return h("div", { className: "bm-dd" }, "‹ ", h("b", {}, o.label ?? "—"), " ›"); };
export const TextField = (p) => h("div", { className: "bm-tf" }, h("div", { className: "bm-tfl" }, p.label), h("div", { className: "bm-tfi" }, p.value || p.placeholder));
export const Navigation = {}, staticClasses = {}, appDetailsClasses = {};
export const Router = { get MainRunningApp() { return { appid: window.__APPID }; } };
// showModal keeps the dialog's element: the bench calls its own handlers (onOK, onDone) as the dialog would
export const afterPatch = () => {}, createReactTreePatcher = () => () => {}, findInReactTree = () => null, showModal = (el) => { window.__lastModal = el; };
