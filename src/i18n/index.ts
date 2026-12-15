// Localization: the plugin follows Steam's language. Spanish when Steam is in Spanish, English otherwise.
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
  let s = dict[key] ?? es[key] ?? key;
  if (vars) s = s.replace(/\{(\w+)\}/g, (m, k) => (k in vars ? String(vars[k] ?? "") : m));
  return s;
}
