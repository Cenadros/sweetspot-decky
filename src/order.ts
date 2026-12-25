import { callable } from "@decky/api";
import type { Answer, Call } from "./orders";

/** Every order of the player's goes this way, with whose view it was given on (src/orders.ts). */
export const order: Call = callable<[appid: number, whose: string | null, name: string, args: unknown[]], Answer>("order");
