// Localization: the plugin follows Steam's language. Spanish when Steam is in Spanish, English otherwise.
import { translated } from "./parts";
import { es } from "./es";
import { en } from "./en";

export type Lang = "es" | "en";
export type Key = keyof typeof es;

function detect(): Lang {
  try {
    const forced = localStorage.getItem("sweetspot:lang"); // testing only
    if (forced === "es" || forced === "en") return forced;
    const loc = (window as any).LocalizationManager?.m_rgLocalesToUse?.[0] ?? navigator.language ?? "en";
    return String(loc).toLowerCase().startsWith("es") ? "es" : "en";
  } catch {
    return "en";
  }
}

export const lang: Lang = detect();
/** BCP 47 locale for numbers and dates. */
export const locale = lang === "es" ? "es-ES" : "en-US";

const dict: Record<Key, string> = lang === "es" ? es : en;

/** Translated text for `key`, with `{name}` placeholders replaced from `vars`. */
export function t(key: Key, vars?: Record<string, string | number | null | undefined>): string {
  // singular: with n = 1, a "<key>.one" text wins when there is one ("1 partida", not "1 partidas")
  const one: string | undefined =
    Number(vars?.n) === 1 ? ((dict as Record<string, string>)[key + ".one"] ?? (es as Record<string, string>)[key + ".one"]) : undefined;
  let s: string = one ?? dict[key] ?? es[key] ?? key;
  if (vars) s = s.replace(/\{(\w+)\}/g, (m, k) => (k in vars ? String(vars[k] ?? "") : m));
  return s;
}

// Spanish display text coming from the backend/profiles (setting names, values, summaries…) stays Spanish
// internally; the backend sends a Spanish → UI-language map with each game (empty in Spanish).
let dyn: Record<string, string> = {};

/** Map for the game currently loaded (from get_game's `i18n`). */
export function setDynamic(map: Record<string, string> | null | undefined): void {
  dyn = map ?? {};
}

/** Display text of a backend/profile string. Only for rendering, never for comparisons. */
export function tx<T extends string | null | undefined>(s: T): T | string {
  return s && translated(dyn, s);
}
