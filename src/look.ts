import { callable } from "@decky/api";
import type { Look } from "./looks";

/** What a view shows besides get_game's, for the game it's of (src/looks.ts, readsOf). */
export const look: Look = callable<[appid: number, whose: string | null, name: string, args: unknown[]], { done: boolean; out?: any }>("look");
