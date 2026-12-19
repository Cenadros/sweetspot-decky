/** Keeps Steam's Quick Access menu from repeating the plugin tabs when SweetSpot's own tab is added or removed.
 *
 * Decky (v4.0.0, TabsHook.render) appends every registered tab to Steam's list whenever the number of Decky tabs in
 * that list differs from the number registered, and it never takes any out. Steam may keep the same list between
 * renders, so a tab removed and added again (an update) leaves the numbers different for good: the tabs repeat, with
 * more copies each time the menu opens, until Steam restarts. */

type SteamTab = { key?: unknown; decky?: boolean } | null | undefined;

/** Takes the registered Decky tabs, and copies left by an earlier version, out of a Steam tab list, in place. */
export function dropDeckyTabs(list: SteamTab[], registered: Set<string>): void {
  for (let i = list.length - 1; i >= 0; i--) {
    const tab = list[i];
    if (tab?.decky && registered.has(String(tab.key))) list.splice(i, 1);
  }
}

/** Every tab list with Decky tabs in Steam's React tree (the menu is drawn from the SharedJSContext root). */
function steamTabLists(): Set<SteamTab[]> {
  const found = new Set<SteamTab[]>();
  const el = document.getElementById("root") as any;
  const key = el && Object.keys(el).find((k) => k.startsWith("__reactContainer$"));
  if (!key) return found;
  const container = el[key];
  const stack: any[] = [container.stateNode?.current ?? container];
  while (stack.length) {
    const fiber = stack.pop();
    const tabs = fiber.memoizedProps?.tabs;
    if (Array.isArray(tabs) && tabs.some((t) => t?.decky)) found.add(tabs);
    if (fiber.sibling) stack.push(fiber.sibling);
    if (fiber.child) stack.push(fiber.child);
  }
  return found;
}

/** Call right before changing the registered tabs, in the same tick: with none of them left in Steam's list, Decky's
 * next render adds each one once. If Steam's tree can't be read, nothing is touched. */
export function resetSteamTabs(hook: any, ownId: number): void {
  try {
    const registered = new Set<string>([String(ownId)]);
    for (const tab of hook?.qamState?._tabs ?? []) registered.add(String(tab.id));
    for (const list of steamTabLists()) dropDeckyTabs(list, registered);
  } catch (e) {
    console.warn("[SweetSpot] Quick Access tabs not reset", e);
  }
}
