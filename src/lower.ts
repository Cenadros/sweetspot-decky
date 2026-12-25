import type { Orders } from "./orders";
import type { Result } from "./optimize";
import type { FpsOutcome } from "./fpscap";

/** "Lower to N FPS": the priority it's accepted for and the target are kept, and then the limits go with them; without them, they stay as
 * they were (null). A step that's refused is in o.refused(), and none goes after it. */
export async function lowerTo(o: Orders, appid: number, goal: string, fps: number,
                              power: (() => Promise<Result>) | null, limit: ((power?: Result) => Promise<FpsOutcome>) | null): Promise<Result[] | null> {
  for (const [name, x] of [["set_game_goal", goal], ["set_fps_target", fps]] as const)
    if ((await o<boolean>(name)(appid, x).catch(() => false)) !== true) return null;
  const rs: Result[] = [];
  if (power) rs.push(await power());
  if (limit && o.refused() === null && (await limit(rs[0]).catch((): FpsOutcome => "failed")) === "failed")
    rs.push({ part: "fps_limit", state: "failed", reason: "rejected" });
  return rs;
}
