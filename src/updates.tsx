// In-plugin updates (design v12): GitHub releases checked once per plugin load, a card under the tabs when no game
// is running, the notes in a Decky modal, and Decky's own installer (it checks the hash, asks to confirm and
// reloads only SweetSpot). The backend half is advisor/updater.py and main.py's update_* methods.
import { DialogButton, Focusable, ModalRoot, Navigation, Router, ToggleField, showModal } from "@decky/ui";
import { callable, toaster } from "@decky/api";
import { ReactElement, useEffect, useState } from "react";
import { lang, t } from "./i18n";

type Notes = { en: string[]; es: string[]; important: { en: string[]; es: string[] } };
type Release = { version: string; date: string; url: string; notes: Notes };
export type UpdateInfo = {
  current: string;
  test: boolean;
  enabled: boolean;
  skip: string | null;
  just_updated: string | null;
  newer?: Release[];
  error?: string | null;
  checked_at?: number;
};
type Prepared = { ok: boolean; error?: string; url?: string; sha256?: string; version?: string };

const updateInfo = callable<[force: boolean, startup: boolean], UpdateInfo>("update_info");
const updateSettings = callable<[enabled: boolean | null, skip: string | null], boolean>("update_settings");
const updatePrepare = callable<[version: string], Prepared>("update_prepare");

// One shared state for every panel view; components re-render through `use()`.
// installing: downloading and checking that version; asked: handed to Decky, whose confirmation may still be open
type State = { info: UpdateInfo | null; checking: boolean; installing: string | null; asked: string | null; note: string | null };
let state: State = { info: null, checking: false, installing: null, asked: null, note: null };
const subs = new Set<(s: State) => void>();
const set = (p: Partial<State>) => {
  state = { ...state, ...p };
  subs.forEach((f) => f(state));
};
function use(): State {
  const [s, setS] = useState(state);
  useEffect(() => {
    subs.add(setS);
    setS(state);
    if (state.info?.error && !state.checking) checkUpdates();
    return () => {
      subs.delete(setS);
    };
  }, []);
  return s;
}

export async function checkUpdates(force = false, startup = false) {
  set({ checking: true, note: null });
  try {
    const info = await updateInfo(force, startup);
    set({ info, checking: false });
    if (info.just_updated) {
      toaster.toast({ title: t("upd.toast", { v: info.just_updated }), body: t("upd.toast.body"), duration: 6000 } as any);
    }
  } catch {
    set({ checking: false });
  }
}

const gameRunning = () => !!(Router as any)?.MainRunningApp?.appid;
// the footer shows what a manual check found even with the notices off; the card only when they are on
const latest = (i: UpdateInfo | null) => (i?.newer?.length ? i.newer[0] : null);
const plain = (x: string) => x.replace(/\*\*/g, "").replace(/\[([^\]]+)\]\([^)]*\)/g, "$1").replace(/`/g, "");
const notesOf = (r: Release) => {
  const own = lang === "es" ? r.notes.es : r.notes.en;
  const imp = lang === "es" ? r.notes.important.es : r.notes.important.en;
  // no Spanish notes: the English ones, marked
  const english = lang === "es" && !r.notes.es.length && !imp.length && r.notes.en.length + r.notes.important.en.length > 0;
  return { items: english ? r.notes.en : own, important: english ? r.notes.important.en : imp, english };
};
const dmy = (d: string) => {
  const m = /^(\d{4})-(\d{2})-(\d{2})/.exec(d);
  if (!m) return d;
  const year = m[1] !== String(new Date().getFullYear()) ? `/${m[1]}` : "";
  return lang === "es" ? `${m[3]}/${m[2]}${year}` : `${m[2]}/${m[3]}${year}`;
};
function ago(ts?: number): string {
  if (!ts) return "";
  const min = Math.max(0, Math.round((Date.now() / 1000 - ts) / 60));
  if (min < 2) return t("upd.ago.now");
  if (min < 60) return t("upd.ago.min", { n: min });
  if (min < 48 * 60) return t("upd.ago.h", { n: Math.round(min / 60) });
  return t("upd.ago.d", { n: Math.round(min / 1440) });
}

async function install(r: Release, close: () => void) {
  close();
  // a second press must not open a second Decky confirmation; "Back" on the card clears `asked`
  if (state.installing || state.asked) return;
  set({ installing: r.version, note: null });
  const p = await updatePrepare(r.version).catch(() => ({ ok: false, error: "network" }) as Prepared);
  if (!p.ok || !p.url || !p.sha256) {
    set({ installing: null, note: p.error === "corrupt" ? "corrupt" : "network" });
    return;
  }
  // Decky's installer: 2 = update. It asks to confirm, checks the hash, replaces the folder and reloads SweetSpot, so
  // on success this code is gone. Whether the player cancelled can't be told from here: the card waits for "Back".
  set({ installing: null, asked: r.version });
  (window as any).DeckyBackend.call("utilities/install_plugin", p.url, "SweetSpot", p.version, p.sha256, 2).catch(() => {});
}

function UpdateModal(props: { closeModal?: () => void }) {
  const info = state.info!;
  const list = (info.newer ?? []).slice(0, 5);
  const top = list[0];
  const running = gameRunning();
  const close = () => props.closeModal?.();
  return (
    <ModalRoot onCancel={close} closeModal={close}>
      <style>{UPDATE_CSS}</style>
      <div className="aa-upd-m">
        <div className="aa-upd-h">SweetSpot {info.current} → {top.version}</div>
        <div className="aa-upd-sub">
          {(info.newer ?? []).length === 1
            ? t("upd.modal.one", { date: dmy(top.date) })
            : t("upd.modal.many", { n: (info.newer ?? []).length, date: dmy(top.date) })}
        </div>
        {/* first in the DOM so the controller starts on "Update"; shown below the notes (CSS order) */}
        <div className={running ? "aa-upd-warn" : "aa-upd-keep"}>{t(running ? "upd.modal.running" : "upd.modal.keep")}</div>
        <Focusable className="aa-upd-btns" flow-children="row">
          {!running && (
            <DialogButton className="aa-upd-go" preferredFocus onClick={() => install(top, close)}>
              {t("upd.modal.update")}
            </DialogButton>
          )}
          <DialogButton preferredFocus={running} onClick={close}>
            {t("upd.modal.close")}
          </DialogButton>
        </Focusable>
        <Focusable className="aa-upd-links" flow-children="row">
          <DialogButton
            className="aa-upd-link"
            onClick={() => {
              close();
              Navigation.CloseSideMenus();
              Navigation.NavigateToExternalWeb(top.url);
            }}
          >
            {t("upd.modal.github")}
          </DialogButton>
          <DialogButton
            className="aa-upd-link"
            onClick={() => {
              updateSettings(null, top.version).catch(() => {});
              if (state.info) set({ info: { ...state.info, skip: top.version } });
              close();
            }}
          >
            {t("upd.modal.skip", { v: top.version })}
          </DialogButton>
        </Focusable>
        {list.map((r) => {
          const n = notesOf(r);
          return n.important.length ? (
            <div key={"i" + r.version} className="aa-upd-imp">
              <b>{t("upd.modal.important", { v: r.version })}</b> {n.important.map(plain).join(" ")}
            </div>
          ) : null;
        })}
        <Focusable className="aa-upd-notes" flow-children="column">
          {list.map((r) => {
            const n = notesOf(r);
            return (
              <Focusable key={r.version} className="aa-upd-ver" noFocusRing onActivate={() => {}}>
                <div className="aa-upd-vh">
                  {r.version}
                  {n.english && <span> · {t("upd.modal.english")}</span>}
                </div>
                <ul>
                  {n.items.map((x, i) => (
                    <li key={i}>{plain(x)}</li>
                  ))}
                </ul>
              </Focusable>
            );
          })}
        </Focusable>
      </div>
    </ModalRoot>
  );
}

const openNotes = () => showModal(<UpdateModal />);

/** Card under the tabs (game page) or under the list ("Your games"): a newer release, no game running, not skipped. */
export function UpdateCard() {
  const s = use();
  const r = latest(s.info);
  if (!r || !s.info!.enabled || r.version === s.info!.skip || gameRunning()) return null;
  const cur = s.info!.current;
  const err = s.note === "network" || s.note === "corrupt" ? s.note : null;
  let title = t("upd.card.title", { v: r.version });
  let sub = t("upd.card.current", { v: cur });
  let button: [string, () => void] | null = [t("upd.card.see"), openNotes];
  if (s.installing) [title, sub, button] = [t("upd.card.downloading", { v: s.installing }), t("upd.card.checking"), null];
  else if (s.asked)
    [title, sub, button] = [t("upd.card.asked", { v: s.asked }), t("upd.card.askedSub", { cur }), [t("upd.card.back"), () => set({ asked: null })]];
  else if (err) [title, sub, button] = [t(`upd.err.${err}`, { v: r.version }), t(`upd.err.${err}.sub`, { cur }), [t("upd.retry"), () => install(r, () => {})]];
  return (
    <Focusable className={"aa-upd" + (err ? " aa-upd-bad" : "")} flow-children="row">
      {!s.installing && !s.asked && <span className="aa-udot" />}
      <div className="aa-upd-t">
        <b>{title}</b>
        <small>{sub}</small>
      </div>
      {button && (
        <DialogButton className="aa-upd-btn" onClick={button[1]}>
          {button[0]}
        </DialogButton>
      )}
    </Focusable>
  );
}

/** Footer line: version, what's new or up to date, when it was checked, and a manual check. */
export function UpdateFooter() {
  const s = use();
  const i = s.info;
  if (!i) return null;
  const r = latest(i);
  const parts: ReactElement[] = [];
  let action: [string, () => void] | null = null;
  if (s.installing || s.asked) parts.push(<span key="x">{t("upd.foot.installing", { v: s.installing || s.asked })}</span>);
  else if (s.checking) parts.push(<span key="x">{t("upd.foot.checking")}</span>);
  else if (r && gameRunning()) parts.push(<span key="x">{t("upd.foot.closeGame", { v: r.version })}</span>);
  else if (r) action = [t("upd.foot.available", { v: r.version }), openNotes];
  else if (i.error) {
    parts.push(<span key="x" className="aa-err">{t(i.error === "github" ? "upd.foot.github" : "upd.foot.failed")}</span>);
    action = [t("upd.foot.retry"), () => checkUpdates(true)];
  } else {
    if (i.test) parts.push(<span key="t">{t("upd.foot.test")}</span>);
    else if (!i.enabled && !i.checked_at) parts.push(<span key="o">{t("upd.foot.off")}</span>);
    else if (i.checked_at) parts.push(<span key="u">{t("upd.foot.upToDate", { ago: ago(i.checked_at) })}</span>);
    action = [t("upd.foot.checkNow"), () => checkUpdates(true)];
  }
  return (
    <Focusable className="aa-foot aa-upd-foot" flow-children="row">
      {r && i.enabled && r.version !== i.skip && <span className="aa-udot" />}
      <span>SweetSpot {i.current}</span>
      {parts.map((p) => [<span key={"s" + p.key} className="aa-sep">·</span>, p])}
      {action && (
        <>
          <span className="aa-sep">·</span>
          <Focusable className="aa-upd-a" onActivate={action[1]} onClick={action[1]}>
            {action[0]}
          </Focusable>
        </>
      )}
    </Focusable>
  );
}

/** "Your games": the on/off switch for the check (it doubles as a privacy opt-out). */
export function UpdateToggle() {
  const s = use();
  if (!s.info) return null;
  return (
    <ToggleField
      label={t("upd.toggle")}
      description={t("upd.toggle.desc")}
      checked={s.info.enabled}
      onChange={(on) => {
        updateSettings(on, null).catch(() => {});
        set({ info: { ...s.info!, enabled: on } });
        if (on) checkUpdates(true);
      }}
    />
  );
}

export const UPDATE_CSS = `
.aa-upd{display:flex;align-items:center;gap:10px;padding:8px 10px;border-radius:8px;background:rgba(26,159,255,.12);box-shadow:inset 0 0 0 1px rgba(26,159,255,.35)}
.aa-upd-t{flex:1;display:flex;flex-direction:column;gap:2px;font-size:13px}
.aa-upd-t small{font-size:11.5px;color:#8b929a}
.aa-upd-btn{min-width:0 !important;width:auto !important;padding:6px 10px !important;font-size:12px !important}
.aa-udot{width:8px;height:8px;border-radius:50%;background:#ff4d4f;display:inline-block;flex:none}
.aa-upd-foot{display:flex;flex-wrap:wrap;align-items:center;justify-content:center;gap:0 2px}
.aa-upd-foot .aa-udot{margin-right:4px}
.aa-upd-a{color:#8cc8ff;font-weight:600;padding:2px 4px;border-radius:4px}
.aa-upd-a.gpfocus{background:rgba(255,255,255,.12)}
.aa-err{color:#ff8a80}
.aa-upd-bad{background:rgba(255,77,79,.10);box-shadow:inset 0 0 0 1px rgba(255,77,79,.4)}
.aa-sep{padding:0 4px}
.aa-upd-m{display:flex;flex-direction:column;gap:10px}
.aa-upd-h{font-size:20px;font-weight:800;color:#fff}
.aa-upd-sub{font-size:13px;color:#8b929a}
.aa-upd-imp{font-size:13px;line-height:1.4;color:#ffd08a;background:rgba(255,180,84,.12);border-radius:8px;padding:8px 10px}
.aa-upd-notes{display:flex;flex-direction:column;gap:6px;max-height:40vh;overflow-y:auto;background:rgba(0,0,0,.25);border-radius:8px;padding:6px}
.aa-upd-ver{padding:6px 8px;border-radius:6px}
.aa-upd-ver.gpfocus{box-shadow:inset 0 0 0 2px #1a9fff}
.aa-upd-vh{font-size:12px;font-weight:700;color:#c7cbd1}
.aa-upd-vh span{font-weight:400;color:#8b929a}
.aa-upd-ver ul{margin:4px 0 0;padding-left:18px;font-size:13px;line-height:1.4;color:#dcdedf}
.aa-upd-imp,.aa-upd-notes{order:1}
.aa-upd-keep,.aa-upd-warn{order:2}
.aa-upd-btns{order:3}
.aa-upd-links{order:4}
.aa-upd-keep{font-size:12.5px;color:#b8bcbf;line-height:1.4}
.aa-upd-warn{font-size:12.5px;color:#f0b35a;line-height:1.4}
.aa-upd-btns{display:grid;grid-template-columns:1fr 1fr;gap:8px}
.aa-upd-links{display:flex;justify-content:space-between;gap:8px}
.aa-upd-link{width:auto !important;min-width:0 !important;background:none !important;color:#8cc8ff !important;font-size:13px !important;padding:6px 8px !important}
`;
