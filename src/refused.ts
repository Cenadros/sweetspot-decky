import { partList } from "./caps";
import { t } from "./i18n";
import { saidOf, type Stopped } from "./orders";

/** What's said of a press that stopped because it wasn't for the game the shortcut opens now, or that isn't known (src/orders.ts). */
export const refusedText = (s: Stopped): string =>
  saidOf(s).map((x) => t(x.key as any, x.parts ? { parts: partList(x.parts, "refused.part.") } : undefined)).join(" ");
