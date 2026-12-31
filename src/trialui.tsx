// "Comparar dos límites de potencia" in the Measure tab (block U2.3, docs/design/u2 screens 10–23): the cards, the
// two modals and the notices. Which screen and which actions come from src/trial.ts (pure, tested); the trial
// itself is the backend's (py_modules/advisor/trial.py): this only asks it (trial_* calls) and shows its answer.
import { ConfirmModal, DialogButton, Dropdown, Focusable, TextField, showModal } from "@decky/ui";
import { toaster } from "@decky/api";
import { Fragment, useEffect, useRef, useState } from "react";
import { FaCheck, FaExclamationTriangle, FaFlask, FaInfoCircle, FaUndo } from "react-icons/fa";
import { locale, t } from "./i18n";
import { look } from "./look";
import { Another, readsOf } from "./looks";
import * as TR from "./trial";
import { order } from "./order";
import { perGame, WAIT_MS } from "./loads";
import { refusedText } from "./refused";
import { ordersOn } from "./orders";

export type TrialData = { trial: TR.TrialView | null; offer: TR.Offer | null; store_ok: boolean };
type Answer = { ok: boolean; why?: string | null; trial?: TR.TrialView | null };


const num = (n: number) => n.toLocaleString(locale, { maximumFractionDigits: 1 });
/** A session's "2026-12-20 18:05" as the language says it ("20 dic, 18:05"); any other text as it is. */
function when(s: string): string {
  const m = /^(\d{4})-(\d{2})-(\d{2}) (\d{2}):(\d{2})$/.exec(s);
  if (!m) return s;
  return new Date(+m[1], +m[2] - 1, +m[3], +m[4], +m[5])
    .toLocaleString(locale, { day: "numeric", month: "short", hour: "2-digit", minute: "2-digit" });
}
/** A text of trial.ts: numbers with the language's decimal mark, the game's name always at hand. */
export function tt(x: TR.Txt | null | undefined, game: string): string {
  if (!x) return "";
  const v: Record<string, string | number | null | undefined> = { game };
  for (const [k, val] of Object.entries(x.v ?? {})) v[k] = typeof val === "number" ? num(val) : typeof val === "string" ? when(val) : val;
  return t(x.k as any, v);
}

// ----- the backend's notices ("trial" events): every open card reloads; the ones worth a toast get one
const listeners = new Set<(appid: number) => void>();
const noticed = new Map<number, number>(); // how many of each game: a dialog may be answered once the card it came from isn't there to hear them
export function trialEvent(appid: number, e: { kind?: string; value?: number; auto_stopped?: boolean }) {
  noticed.set(appid, (noticed.get(appid) ?? 0) + 1);
  listeners.forEach((f) => f(appid));
  const k = e?.kind;
  const body =
    k === "window_10" ? t("tr.toast.window" as any)
    : k === "restored" ? t("tr.toast.restored" as any, { w: e.value != null ? num(e.value) : "—" })
    : k === "kept" ? t("tr.toast.kept" as any, { w: e.value != null ? num(e.value) : "—" })
    : k === "restore_failed" ? t("tr.toast.failed" as any)
    : null;
  if (body) toaster.toast({ title: "SweetSpot", body });
}

// ----- "Entendido" / "Ahora no" / "Cerrar": folds that very state's card (never a warning still standing)
const ACK = "sweetspot:trialAck";
const ackKey = (tv: TR.TrialView | null) =>
  tv ? [tv.id, tv.state, tv.why ?? "", tv.session_b?.at ?? "", tv.restore?.result ?? "", tv.restore?.why ?? ""].join("|") : "";
function acks(): Record<string, string> {
  try {
    return JSON.parse(localStorage.getItem(ACK) ?? "{}") ?? {};
  } catch {
    return {};
  }
}
function setAck(appid: number, key: string) {
  const a = acks();
  a[String(appid)] = key;
  try {
    localStorage.setItem(ACK, JSON.stringify(a));
  } catch {}
}
// a folded card that still asks for something comes back: a refused restore, a restore waiting on another
// controller (its manual way out), and the result screen once seen are the only ones "Entendido" can hide
const FOLDABLE = new Set(["restore_pending", "restore_on_launch", "ready_2", "done", "cancelled", "expired"]);

const SLOW_MS = 60000; // with something on screen, how long the next answer may take before it's said
const offerOf = (d: TrialData): TR.Offer | null => (d.store_ok === false ? { ok: false, why: "store" } : d.offer);
/** The game's trial, reloaded while the panel is open (faster while it is being played) and on every notice.
 * The poll asks for nothing while one's still to answer; a notice, what was done with the trial, "Try again" or another view do, and what was asked for before is dropped.
 * whose: the game its id stands for (get_game): another one's trial goes with it. onStray: it's another one's by now; cameBack: how many times it was loaded again for that. */
export function useTrial(appid: number, active: boolean, running: boolean, whose: string | undefined,
  onStray: (appid: number, whose: string | undefined) => void, cameBack: number) {
  const [d, setD] = useState<{ appid: number; whose?: string; d: TrialData } | null>(null);
  const [err, setErr] = useState(false);
  const [old, setOld] = useState(false); // there's been a notice since what's on screen was read: it still says what it says, but there's nothing to do from it
  const [again, setAgain] = useState(false); // tried again by the player: once at a time
  const loads = useRef(perGame<string>()).current;
  const key = `${appid}|${whose ?? ""}`;
  const force = useRef<{ n?: number; of: string } | null>(null); // what's been read and still stands: none since a notice, an error or another game, till it's read again; and another one as soon as it's read to be another trial, or not to be where it was (TR.standing). What's drawn gives its orders by it (stands)
  const cur = useRef<{ key: string | null; has: boolean; again: boolean }>({ key, has: false, again });
  cur.current = { key, has: d?.appid === appid && d.whose === whose && !old, again };
  useEffect(() => () => { loads.stop(); cur.current = { key: null, has: false, again: false }; }, []);
  const load = (soon = false) => { // soon: said as late as if there were nothing on screen
    // a late answer (or a modal's reload) for another game never replaces this one's
    void loads(key, () => readsOf(look, whose)<TrialData>("trial_get")(appid), () => cur.current.key,
      (e) => (e instanceof Another ? onStray(appid, whose) : ((force.current = null), setErr(true))),
      () => { force.current = null; setErr(true); setAgain(false); }, cur.current.has && !soon ? SLOW_MS : WAIT_MS)
      .then((x) => {
        if (!x) return;
        const of = TR.standing(x.trial, offerOf(x));
        if (force.current?.of !== of) force.current = { n: noticed.get(appid), of };
        setD({ appid, whose, d: x });
        setErr(false);
        setOld(false);
      })
      .catch(() => {})
      .then(() => { if (cur.current.key === key && !loads.pending(key)) setAgain(false); });
  };
  const poll = () => { if (!loads.pending(key)) load(); };
  useEffect(() => {
    force.current = null;
    setD(null);
    setErr(false);
    setAgain(false);
  }, [appid, whose]);
  const loaded = useRef(""); // what the last one was asked for: the menu opened again on the same asks for no other beside it
  useEffect(() => {
    const f = (a: number) => {
      if (a !== appid) return;
      force.current = null;
      setOld(true); // (it isn't taken away: a limit that couldn't be put back is still said)
      if (active) return load(true);
      // with the menu closed: what's on its way is from before the notice too, and it's read again as it's opened
      loads.drop(key);
      setAgain(false);
    };
    listeners.add(f);
    return () => void listeners.delete(f);
  }, [appid, active, whose]);
  useEffect(() => {
    if (!active) return;
    const mine = `${key}|${running}|${cameBack}`;
    if (loaded.current === mine) poll();
    else load();
    loaded.current = mine;
    const iv = setInterval(poll, running ? 10000 : 30000);
    return () => clearInterval(iv);
  }, [appid, active, running, whose, cameBack]);
  const [ackV, setAckV] = useState(0);
  const data = d?.appid === appid && d.whose === whose ? d.d : null;
  const tv = data?.trial ?? null;
  const acked = !!tv && FOLDABLE.has(tv.state) && acks()[String(appid)] === ackKey(tv);
  const m = data ? TR.model(tv, offerOf(data), acked, num) : null;
  const drawn = force.current;
  return {
    /** Asked right as an order's given, however long ago its button, list or dialog was drawn: what it was drawn from still stands */
    stands: () => drawn !== null && drawn === force.current && drawn.n === noticed.get(appid),
    data, err, old, m, whose, reload: () => load(), again,
    retry: () => { if (!cur.current.again) setAgain((cur.current.again = true)), load(true); },
    ack: () => (setAck(appid, ackKey(tv)), setAckV(ackV + 1)),
  };
}
export type Trial = ReturnType<typeof useTrial>;

const why = (w: string | null | undefined) =>
  w === "running" ? t("tr.why.running" as any) : w === "confirm" ? t("tr.why.confirm" as any)
  : w === "busy" ? t("tr.why.busy" as any) : w === "state" ? t("tr.why.state" as any)
  : w === "not_offered" || w === "store" ? t(TR.offerKey(w) as any) : t(TR.whyKey(w) as any);

/** An order about the trial, on the view (or the dialog) of `whose`. */
async function act(whose: string | undefined, name: string, appid: number, args: unknown[], reload: () => void, okText?: string) {
  const o = ordersOn(order, whose);
  const r = await o<Answer>(name)(appid, ...args).catch(() => ({ ok: false, why: null }) as Answer);
  const no = o.refused(); // another game's by now, or not known: never said as done
  if (no !== null) toaster.toast({ title: "SweetSpot", body: refusedText(no) });
  else if (!r.ok) toaster.toast({ title: "SweetSpot", body: r.why ? t("tr.prep.err" as any, { why: why(r.why) }) : t("tr.err" as any) });
  else if (okText) toaster.toast({ title: "SweetSpot", body: okText });
  reload();
  return r.ok;
}

// ----- screen 10: what it is (before anything is prepared)
export function IntroModal({ game, offer, closeModal, onNext }: {
  game: string; offer: TR.Offer; closeModal?: () => void; onNext: () => void;
}) {
  const step = offer.step ?? 1;
  const cur = offer.current;
  const rows: [string, string][] = [
    [t("tr.intro.k.n" as any), t("tr.intro.v.n" as any)],
    [t("tr.intro.k.when" as any), t("tr.intro.v.when" as any)],
    [t("tr.intro.k.what" as any), t("tr.intro.v.what" as any)],
    [t("tr.k.s1" as any), cur != null ? `${t("tr.intro.v.s1" as any)}, ${num(cur)} W` : t("tr.intro.v.s1" as any)],
    [t("tr.k.s2" as any), t("tr.intro.v.s2" as any, { step: num(step) })],
  ];
  return (
    <ConfirmModal
      closeModal={closeModal}
      strTitle={t("tr.intro.title" as any, { game })}
      strDescription={
        <div className="aa-tr-modal">
          <div>{t((offer.graphics === "opaque" ? "tr.intro.leadOpaque" : "tr.intro.lead") as any)}</div>
          <div className="aa-tr-kv">
            {rows.map(([k, v]) => (
              <Fragment key={k}>
                <span>{k}</span>
                <b>{v}</b>
              </Fragment>
            ))}
          </div>
          <div className="aa-tr-small">{t("tr.intro.foot" as any)}</div>
        </div>
      }
      strOKButtonText={t("tr.continue" as any)}
      strCancelButtonText={t("tr.notNow" as any)}
      onOK={onNext}
    />
  );
}

// ----- screen 11 (session 1) and session 2's confirmation for graphics SweetSpot can't read
export function PrepareModal({ appid, whose, game, offer, n, closeModal, reload }: {
  appid: number; whose?: string; game: string; offer: TR.Offer; n: 1 | 2; closeModal?: () => void; reload: () => void;
}) {
  const opaque = offer.graphics === "opaque";
  const [scene, setScene] = useState("");
  const [ok, setOk] = useState(!opaque && n === 2);
  const lastTap = useRef(0);
  const toggle = () => {
    // A and a tap may both arrive for one press: one toggle
    const now = Date.now();
    if (now - lastTap.current < 400) return;
    lastTap.current = now;
    setOk((v) => !v);
  };
  const opts = n === 1 && offer.mode === "auto" && offer.current != null ? TR.limitOptions(offer, offer.current) : [];
  const [lim, setLim] = useState<number | null>(opts[0] ?? null);
  const go = async () => {
    const done = await act(whose, "trial_prepare", appid, n === 1 ? [scene.trim() || null, ok, lim] : [null, ok, null], reload, t("tr.done.ok" as any),
    );
    if (done) closeModal?.();
  };
  return (
    <ConfirmModal
      closeModal={closeModal}
      bOKDisabled={!ok}
      strTitle={t((n === 1 ? "tr.prep.title" : "tr.prep2.title") as any)}
      strDescription={
        <Focusable className="aa-tr-modal" flow-children="column">
          {n === 1 && (
            <TextField
              label={t("tr.prep.scene" as any)}
              placeholder={t("tr.prep.sceneHint" as any)}
              value={scene}
              onChange={(e) => setScene(e.target.value.slice(0, 80))}
            />
          )}
          {n === 1 && offer.mode === "auto" && (
            <div className="aa-tr-limit">
              <span>{t("tr.prep.limit" as any)}</span>
              {opts.length > 0 ? (
                <Dropdown
                  rgOptions={opts.map((w) => ({ data: w, label: `${num(w)} W` }))}
                  selectedOption={lim}
                  onChange={(o) => setLim(o.data)}
                />
              ) : (
                <b>{t("tr.prep.limitAuto" as any, { step: num(offer.step ?? 1) })}</b>
              )}
            </div>
          )}
          {(n === 1 || opaque) && (
            <Focusable
              className={"aa-tr-check" + (ok ? " aa-tr-on" : "")}
              onActivate={toggle}
              onClick={toggle}
              preferredFocus
            >
              <span className="aa-tr-box">{ok ? <FaCheck size={12} /> : null}</span>
              <span>{t((n === 1 ? "tr.prep.confirm" : "tr.prep2.confirm") as any)}</span>
            </Focusable>
          )}
          <div className="aa-tr-small">
            {n === 1 ? t("tr.prep.body" as any, { game }) : t("tr.prep2.body" as any, { game })}
          </div>
          {!ok && <div className="aa-tr-small aa-tr-need">{t("tr.prep.need" as any)}</div>}
        </Focusable>
      }
      strOKButtonText={t((n === 1 ? "tr.prep.btn" : "tr.prep2.btn") as any)}
      strCancelButtonText={t("common.cancel" as any)}
      onOK={go}
    />
  );
}

const ICON = { flask: FaFlask, back: FaUndo, warn: FaExclamationTriangle, check: FaCheck, info: FaInfoCircle, off: FaInfoCircle };
// where a card's actions go against its notes (as in each screen of the design)
const ACTIONS_FIRST = new Set(["13", "18", "21", "ready_1", "19"]);

const RESTORING = new Set(["restore_failed", "restore_pending", "restore_on_launch"]);

/** The trial's card in the Measure tab. place: "top" for a trial under way, "bottom" for the offer (or why not). */
export function TrialCard({ appid, game, tr, running, place }: {
  appid: number; game: string; tr: Trial; running: boolean; place: "top" | "bottom";
}) {
  const m = tr.m;
  const offer = tr.data?.offer ?? null;
  const tv = tr.data?.trial ?? null;
  // never silently gone: a refused restore may be behind it. Said once, at the top; and what was offered before isn't any more till it's read again
  const failed = tr.err && place === "top" ? (
      <div className="aa-card aa-pane aa-tr aa-tr-warn">
        <div className="aa-tr-h">
          <FaExclamationTriangle size={13} />
          <span>{t("tr.loadErr" as any)}</span>
        </div>
        <DialogButton className="aa-secondary" onClick={tr.retry}>{t(tr.again ? "common.retrying" : "m3.retry")}</DialogButton>
      </div>
  ) : null;
  if (!m || (tr.err && !(tv && RESTORING.has(tv.state)))) return failed; // (the player's limit still to be put back is said below it)
  const bottom = m.id === "entry" || m.id === "22" || m.id === "23";
  if ((place === "bottom") !== bottom || (bottom && (tr.old || tr.err))) return failed;
  const stale = (a?: TR.Act) => (tr.old || tr.err) && a !== "ack" && a !== "close"; // (those only fold this very card)
  const x = (y: TR.Txt | null | undefined) => tt(y, game);
  const Icon = ICON[m.icon];
  const needsClosed = (a: TR.Act) => a === "start" || a === "prepare1" || a === "prepare2";

  /** Gives the order only if what's drawn still stands as it's given; if not, it says it wasn't */
  const still = (f: () => unknown) => (tr.stands() ? f() : void toaster.toast({ title: "SweetSpot", body: t("tr.err" as any) }));
  const run = (a: TR.Act) => (a === "ack" || a === "close" ? tr.ack() : still(() => give(a))); // (those only fold this very card)
  const give = async (a: TR.Act) => {
    if (a === "start") {
      if (!offer?.ok) return;
      const prep = () => showModal(<PrepareModal appid={appid} whose={tr.whose} game={game} offer={offer} n={1} reload={tr.reload} />);
      // Panel de Control or a profile SweetSpot doesn't keep: the card already says how; the player only confirms
      if (offer.mode === "manual") return prep();
      return showModal(<IntroModal game={game} offer={offer} onNext={() => setTimeout(() => still(prep), 0)} />);
    }
    if (a === "prepare1") return act(tr.whose, "trial_prepare", appid, [null, false, null], tr.reload, t("tr.done.ok" as any));
    if (a === "prepare2") {
      if (tv?.graphics === "opaque" && offer)
        return showModal(<PrepareModal appid={appid} whose={tr.whose} game={game} offer={{ ...offer, graphics: "opaque" }} n={2} reload={tr.reload} />);
      return act(tr.whose, "trial_prepare", appid, [null, false, null], tr.reload, t("tr.done.ok" as any));
    }
    if (a === "cancel") {
      return showModal(
        <ConfirmModal
          strTitle={t("tr.cancelQ.title" as any)}
          strDescription={tt(TR.cancelText(tv), game)}
          strOKButtonText={t("tr.cancel" as any)}
          strCancelButtonText={t("tr.notNow" as any)}
          onOK={() => still(() => act(tr.whose, "trial_cancel", appid, [], tr.reload))}
        />,
      );
    }
    if (a === "retry") return act(tr.whose, "trial_retry", appid, [], tr.reload);
    if (a === "keep") {
      return showModal(
        <ConfirmModal
          strTitle={t("tr.keepQ.title" as any)}
          strDescription={t("tr.keepQ.body" as any, { game })}
          strOKButtonText={t("tr.keep" as any)}
          strCancelButtonText={t("common.cancel" as any)}
          onOK={() => still(() => act(tr.whose, "trial_keep", appid, [], tr.reload))}
        />,
      );
    }
    return undefined;
  };

  const buttons = (
    <>
      {m.actions.map((a) => (
        <DialogButton
          key={a.id}
          className={a.primary ? "aa-primary" : "aa-secondary"}
          disabled={stale(a.id) || (needsClosed(a.id) && running)}
          onClick={() => run(a.id)}
        >
          {x(a.label)}
        </DialogButton>
      ))}
      {m.actions.some((a) => needsClosed(a.id)) && running && (
        <div className="aa-tr-small aa-tr-need">{t("tr.runningNote" as any, { game })}</div>
      )}
    </>
  );
  const notes = m.small.map((s, i) => <div key={i} className="aa-tr-small">{x(s)}</div>);
  const pick = m.limitPick && offer && tv && tv.limit_a != null ? TR.limitOptions(offer, tv.limit_a) : [];
  return (
    <>
      {failed}
      <Focusable className={`aa-card aa-pane aa-tr aa-tr-${m.tone}`} flow-children="column">
        <div className="aa-tr-h">
          <Icon size={13} />
          <span>{x(m.title)}</span>
        </div>
        {m.lead && <div className="aa-tr-body">{x(m.lead)}</div>}
        {m.result && <Result r={m.result} game={game} />}
        {m.rows.length > 0 && (
          <div className="aa-tr-kv">
            {m.rows.map(([k, v], i) => (
              <Fragment key={i}>
                <span>{x(k)}</span>
                <b>{x(v)}</b>
              </Fragment>
            ))}
          </div>
        )}
        {m.wait && (
          <div className="aa-tr-wait">
            {m.wait.icon === "check" ? <FaCheck size={13} /> : <span className="aa-tr-clock">◷</span>}
            <div>
              <b>{x(m.wait.title)}</b>
              <div>{x(m.wait.body)}</div>
            </div>
          </div>
        )}
        {m.body.map((b, i) => <div key={i} className="aa-tr-body">{x(b)}</div>)}
        {pick.length > 0 && !running && (
          <div className="aa-tr-limit">
            <span>{t("tr.s2.limit" as any)}</span>
            <Dropdown
              rgOptions={pick.map((w) => ({ data: w, label: `${num(w)} W` }))}
              selectedOption={tv?.limit_b ?? pick[0]}
              disabled={stale()}
              onChange={(o) => still(() => act(tr.whose, "trial_set_limit", appid, [o.data], tr.reload))}
            />
          </div>
        )}
        {ACTIONS_FIRST.has(m.id) ? (
          <>
            {buttons}
            {notes}
          </>
        ) : (
          <>
            {notes}
            {buttons}
          </>
        )}
      </Focusable>
      {m.extra && (
        <div className="aa-card aa-pane aa-tr aa-tr-muted">
          <div className="aa-tr-h">
            <FaInfoCircle size={13} />
            <span>{x(m.extra.title)}</span>
          </div>
          <div className="aa-tr-small">{x(m.extra.body)}</div>
        </div>
      )}
    </>
  );
}

// ----- screen 20: the numeric summary first, both sessions identified, then the observation's limits
function Result({ r, game }: { r: TR.ResultModel; game: string }) {
  const x = (y: TR.Txt) => tt(y, game);
  return (
    <>
      <div className="aa-tr-chips">
        <span className="aa-m3-obs">{t("m3.obs")}</span>
        <span className={`aa-m3-conf aa-m3-conf-${r.conf.k === "tr.res.confHigh" ? "high" : "low"}`}>
          {t(r.conf.k === "tr.res.confHigh" ? "m3.conf.high" : "m3.conf.low")}
        </span>
      </div>
      <div className="aa-tr-tiles">
        {r.tiles.map((x2, i) => (
          <div key={i} className="aa-tr-tile">
            <b>{x2.big}</b>
            <span>{x(x2.label)}</span>
            <small>{x2.sub}</small>
          </div>
        ))}
      </div>
      <div className="aa-tr-small">{t("tr.res.obs" as any)}</div>
      <div className="aa-tr-table">
        <div className="aa-tr-kv">
          <span>{t("tr.res.p1" as any)}</span>
          <b>{x(r.dates[0])}</b>
          <span>{t("tr.res.p2" as any)}</span>
          <b>{x(r.dates[1])}</b>
        </div>
        <div className="aa-tr-grid">
          <span />
          <small>{t("tr.res.p1" as any)}</small>
          <small>{t("tr.res.p2" as any)}</small>
          {r.rows.map(([k, a, b], i) => (
            <Fragment key={i}>
              <span>{x(k)}</span>
              <b>{a}</b>
              <b>{b}</b>
            </Fragment>
          ))}
        </div>
        <div className="aa-tr-small">{x(r.conf)}</div>
      </div>
      <div className="aa-tr-small">{x(r.note)}</div>
    </>
  );
}

/** A restore that needs the player stays visible on every tab, not only in Measure (owner decision 4). */
export function TrialNotice({ tr, game, onOpen }: { tr: Trial; game: string; onOpen: () => void }) {
  const tv = tr.data?.trial;
  if (!tv || tv.state !== "restore_failed") return null;
  const a = tv.original ?? tv.limit_a;
  return (
    <div className="aa-card aa-pane aa-tr aa-tr-bad">
      <div className="aa-tr-h">
        <FaExclamationTriangle size={13} />
        <span>{a != null ? t("tr.fail.title" as any, { a: num(a), game }) : t("tr.chip.failed" as any)}</span>
      </div>
      <DialogButton className="aa-secondary" onClick={onOpen}>{t("tr.notice.open" as any)}</DialogButton>
    </div>
  );
}

export const TRIAL_CSS = `
.aa-tr{box-shadow:inset 0 0 0 1px rgba(26,159,255,.45)}
.aa-tr.aa-tr-warn{box-shadow:inset 0 0 0 1px rgba(255,183,77,.55)}
.aa-tr.aa-tr-bad{box-shadow:inset 0 0 0 1px rgba(255,107,107,.6)}
.aa-tr.aa-tr-ok{box-shadow:inset 0 0 0 1px rgba(111,220,174,.5)}
.aa-tr.aa-tr-muted{box-shadow:none}
.aa-tr-h{display:flex;gap:7px;align-items:center;font-size:13px;font-weight:700;color:#e8ebef}
.aa-tr-h svg{flex:none;color:#6db8ff}
.aa-tr-warn .aa-tr-h svg{color:#ffb74d}.aa-tr-bad .aa-tr-h svg{color:#ff8a8a}.aa-tr-ok .aa-tr-h svg{color:#6fdcae}
.aa-tr-kv{display:grid;grid-template-columns:auto 1fr;gap:4px 10px;font-size:13px;align-items:baseline}
.aa-tr-kv>b{text-align:right;white-space:normal}
.aa-tr-wait{display:flex;gap:9px;background:rgba(0,0,0,.22);border-radius:8px;padding:9px 10px;font-size:12px;line-height:1.4;color:#b9c0c8}
.aa-tr-wait b{display:block;font-size:13px;color:#eef1f4;margin-bottom:2px}
.aa-tr-wait svg,.aa-tr-clock{flex:none;color:#6db8ff;margin-top:2px}
.aa-tr-ok .aa-tr-wait svg{color:#6fdcae}
.aa-tr-body{font-size:13px;line-height:1.45;color:#d6dae0}
.aa-tr-small{font-size:12px;line-height:1.45;color:#a9b0b8}
.aa-tr-need{color:#c9ced5;text-align:center}
.aa-tr-limit{display:flex;justify-content:space-between;align-items:center;gap:10px;font-size:13px}
.aa-tr-limit>:last-child{min-width:110px}
.aa-tr-check{display:flex;gap:10px;align-items:flex-start;padding:10px;border-radius:8px;background:rgba(255,255,255,.04);font-size:13px;line-height:1.4}
.aa-tr-check.gpfocus{box-shadow:0 0 0 2px #fff}
.aa-tr-box{flex:none;width:16px;height:16px;border:2px solid #c7cbd1;border-radius:3px;display:flex;align-items:center;justify-content:center;margin-top:1px}
.aa-tr-on .aa-tr-box{background:#1a9fff;border-color:#1a9fff;color:#fff}
.aa-tr-modal{display:flex;flex-direction:column;gap:10px;font-size:14px;line-height:1.45}
.aa-tr-modal .aa-tr-kv{font-size:13px}
.aa-tr-chips{display:flex;gap:6px}
.aa-tr-tiles{display:grid;grid-template-columns:repeat(auto-fit,minmax(90px,1fr));gap:6px}
.aa-tr-tile{background:rgba(0,0,0,.22);border-radius:8px;padding:8px 9px;display:flex;flex-direction:column;gap:2px}
.aa-tr-tile b{font-size:20px;line-height:1.1;white-space:nowrap}
.aa-tr-tile span{font-size:12px;color:#c9ced5;line-height:1.3}
.aa-tr-tile small{font-size:11px;color:#9aa3b2;white-space:nowrap}
.aa-tr-table{display:flex;flex-direction:column;gap:8px;background:rgba(0,0,0,.18);border-radius:8px;padding:9px 10px}
.aa-tr-grid{display:grid;grid-template-columns:1fr auto auto;gap:3px 12px;font-size:13px;align-items:baseline}
.aa-tr-grid>b,.aa-tr-grid>small{text-align:right;white-space:nowrap}
.aa-tr-grid>small{color:#8b929a;font-size:11px}
`;
