/** A controlled trial's writes into Steam's per-game profile (block U2.2), queued until the game is on screen.
 * Pure: Steam and the backend come in as deps (src/steamperf.ts wires them; tests fake them).
 *
 * Only the last request per game is kept (a newer one, or a drop from the backend, replaces it). Right before
 * writing, the backend is asked whether that very request still stands (game, trial, request number, value, power
 * owner, and the system holding what is expected before it); the game must still be on screen with its profile
 * loaded, and the request still the queued one after the answer. Anything else is never written. */
export type TrialWant = { tid: string; req: number; watts: number; restore?: boolean; drop?: boolean };

export type TrialDeps = {
  current(): number; // game on screen (0: none)
  ready(appid: number): boolean; // its profile loaded (false: still loading, or turned on and loading now)
  check(appid: number, w: TrialWant): Promise<boolean>;
  write(appid: number, w: TrialWant): Record<string, unknown>; // throws when Steam refuses; → Steam's values before
  answer(appid: number, data: Record<string, unknown>): void;
};

export function trialQueue(deps: TrialDeps) {
  const queued = new Map<number, TrialWant>();
  let busy = false;
  let inflight: { appid: number; w: TrialWant; voided: boolean } | null = null; // being asked to the backend

  /** The player moved this game's power limit (Steam's own notice, src/steamperf.ts onSettings): nothing of the
   * trial's queued or being asked for that game may be written any more. Synchronous, before any backend answer;
   * each request dropped is answered as voided so the backend doesn't wait for it. */
  function playerChanged(appid: number) {
    const gone: TrialWant[] = [];
    const q = queued.get(appid);
    if (q) {
      queued.delete(appid);
      gone.push(q);
    }
    if (inflight && inflight.appid === appid && !inflight.voided) {
      inflight.voided = true;
      if (inflight.w !== q) gone.push(inflight.w);
    }
    for (const w of gone) deps.answer(appid, { tid: w.tid, req: w.req, voided: true });
  }

  function want(appid: number, w: TrialWant) {
    if (w.drop) {
      const q = queued.get(appid);
      if (q && (!w.tid || q.tid === w.tid)) queued.delete(appid);
      return;
    }
    queued.set(appid, w);
    void flush();
  }

  async function flush(): Promise<void> {
    if (busy) return;
    const appid = deps.current();
    const w = appid ? queued.get(appid) : undefined;
    if (!w || !deps.ready(appid)) return;
    busy = true;
    const mine = { appid, w, voided: false };
    inflight = mine;
    let ok = false;
    try {
      ok = await deps.check(appid, w);
    } catch {
      busy = false;
      inflight = null;
      return; // the backend can't say it stands: not written (it stays queued for the next try)
    }
    busy = false;
    inflight = null;
    if (mine.voided) return flush(); // the player moved the limit while asking: never written (already answered)
    if (queued.get(appid) !== w) return flush(); // replaced or dropped while asking: the newer one goes through
    if (!ok) {
      queued.delete(appid); // it no longer stands (the backend voided it): never written
      return flush();
    }
    if (deps.current() !== appid || !deps.ready(appid)) return; // left the screen meanwhile: kept, asked again
    queued.delete(appid);
    try {
      const before = deps.write(appid, w);
      deps.answer(appid, { tid: w.tid, req: w.req, watts: w.watts, before });
    } catch {
      deps.answer(appid, { tid: w.tid, req: w.req, failed: true });
    }
    return flush();
  }

  return { want, flush, playerChanged, pending: () => [...queued] };
}
