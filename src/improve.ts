// The card of an improvement on offer: its title and what it says, chosen together. Plain, to be tried without Decky (tests/frontend/improve.test.ts)

import type { es } from "./i18n/es";

/** What was seen as a step down was checked, as the backend keeps it. */
export type Seen = { kind?: string; label?: string; base?: number | null; after?: number | null } | null | undefined;
export type Words = { key: keyof typeof es; vars?: Record<string, string | number> };
export type Card = { title: Words; body: Words };

const num = (x: unknown): x is number => typeof x === "number" && Number.isFinite(x);

/** The whole comparison: which setting, and its FPS before and after. A part of it alone isn't told. */
export const compared = (n: Seen): { label: string; base: number; after: number } | null =>
  n && typeof n.label === "string" && n.label.trim() && num(n.base) && num(n.after) ? { label: n.label, base: n.base, after: n.after } : null;

/** only: only the power changes. dir: which way learning went. dec: a number in the interface's language. */
export function improveCard(x: { only: boolean; dir?: string; note?: Seen; fps: number | null | undefined; watts?: number | null; now?: number | null; dec: (n: number) => string }): Card {
  const vars = { fps: x.fps as number };
  if (x.only) {
    const body: Words = x.dir === "back" ? { key: "v8.improve.powerBack", vars } : (x.watts ?? 0) > (x.now ?? 0) ? { key: "v8.improve.powerUp", vars } : { key: "v8.improve.powerDown" };
    return { title: { key: "v8.improve.powerTitle" }, body };
  }
  if (x.dir === "undo") {
    const c = compared(x.note);
    // with no whole comparison nobody knows why from here: it isn't said, nor guessed
    return c
      ? { title: { key: "v8.improve.titleUndo" }, body: { key: "v8.improve.undo", vars: { setting: c.label, base: x.dec(c.base), after: x.dec(c.after) } } }
      : { title: { key: "v8.improve.titleRestore" }, body: { key: "v8.improve.restore" } };
  }
  if (x.dir === "back") return { title: { key: "v8.improve.titleDown", vars }, body: { key: "v8.improve.gfxBack", vars } };
  if (x.dir === "down") return { title: { key: "v8.improve.titleDown", vars }, body: { key: "v8.improve.gfxDown", vars } };
  return { title: { key: "v8.improve.title" }, body: { key: "v8.improve.gfx", vars } };
}
