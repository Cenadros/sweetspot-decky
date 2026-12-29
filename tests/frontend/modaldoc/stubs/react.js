// A tiny React for screenshots only: one stateful component (MeasureTab), rendered to real DOM.
export const Fragment = Symbol("Fragment");
const inst = { hooks: [], i: 0, pending: [] };
let scheduled = false;
export function __schedule() {
  if (scheduled) return;
  scheduled = true;
  setTimeout(() => { scheduled = false; window.__render(); }, 0);
}
/** What's drawn from now on is another tree (a dialog opened from the panel): it has its own hooks */
export function __newTree() { inst.hooks = []; inst.pending = []; }
export function __begin() { inst.i = 0; }
export function __effects() { const p = inst.pending; inst.pending = []; p.forEach((f) => f()); }
export function createElement(type, props, ...children) {
  const p = { ...(props || {}) };
  if (children.length) p.children = children.length === 1 ? children[0] : children;
  return { type, props: p };
}
export function useState(init) {
  const i = inst.i++;
  if (!(i in inst.hooks)) inst.hooks[i] = { v: typeof init === "function" ? init() : init };
  const slot = inst.hooks[i];
  return [slot.v, (x) => { slot.v = typeof x === "function" ? x(slot.v) : x; __schedule(); }];
}
export function useRef(init) {
  const i = inst.i++;
  if (!(i in inst.hooks)) inst.hooks[i] = { current: init };
  return inst.hooks[i];
}
export function useEffect(fn, deps) {
  const i = inst.i++;
  const prev = inst.hooks[i];
  const changed = !prev || !deps || deps.length !== prev.deps.length || deps.some((d, k) => !Object.is(d, prev.deps[k]));
  if (changed) {
    inst.hooks[i] = { deps: deps || [], cleanup: prev?.cleanup };
    inst.pending.push(() => { prev?.cleanup?.(); inst.hooks[i].cleanup = fn(); });
  }
}
export const useContext = () => ({});
export const createContext = (v) => ({ Provider: (p) => p.children, Consumer: (p) => p.children(v) });
export default { createElement, Fragment, useState, useRef, useEffect, useContext, createContext };
