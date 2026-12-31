"""Comparing two power limits: the controlled trial's engine (plan block U2.2, docs/EVIDENCE.md).

The player plays the same game twice: session 1 at their own power limit, session 2 at a lower one that SweetSpot
sets for that session only and puts back afterwards. This module is the trial's state machine, its record on disk
and the temporary limit's recovery. What it reads and writes on the console goes through a port (main.py's
_TrialPort; tests use a fake one):

  whose(appid)          which game the id stands for now ("steam:<id>", or a digest for a shortcut); None while that
                        isn't known: nothing is read, written or decided for it
  owner(appid)          "steam" (the game's Steam profile, SteamOS Manager), "helper" (SweetSpot's own helper),
                        "panel" (Panel de Control: SweetSpot never writes) or None
  read(appid)           the effective power limit now, read from the system (never from what SweetSpot sent); None
                        when it can't be read now (the game isn't the only one running, or hasn't loaded its
                        profile yet): never taken as "not applied"
  settled(appid)        SweetSpot's own writes for the game are done (nothing of its own pending)
  send(appid, msg)      hands a numbered request to the system; returns the answer when it is synchronous (helper),
                        else None (Steam answers later through answer())
  check(...)            (none: the engine's check() is what the writer asks right before writing)
  drop(appid, tid)      the writer forgets a queued request of that trial that no longer stands
  emit(appid, data)     a notice for the panel
  limits(fresh)         (lowest, highest, step) of the power limit this console takes now: it may change (plugged in or
                        not), and lowest and highest are None when it can't be read (nothing is written then). fresh: read at this very
                        moment, never one from just before: what lets a write out asks for that. Nothing outside it is ever written, nor brought into it: another value isn't the player's

Every transition that leads to a write is saved to disk (fsync) before the write is sent. A request is answered
only by an answer carrying the same trial id and request number, once; anything older, repeated or of another game
changes nothing. A trial belongs to one game, not to an app id (Steam keeps a shortcut's id when it opens another
game): it's kept by its game, and for any other it doesn't exist. What was sent before the change can still be
answered (it's noted in its own record), but nothing more is sent until its game is back. A write sent but never confirmed may have been applied: recovery always reads the effective value
first and decides from it. Observation only: nothing here changes a recommendation or what is learned.
"""
import json
import os
import secrets
import threading
import time
from pathlib import Path

from . import performance

VALID_S = 7 * 86400   # session 1 serves for up to 7 days (and less on any incompatible change)
WINDOW_MIN = 10       # minutes of valid window for a session to count
LOAD_S = 30           # after a launch, Steam loads the game's profile: nothing is read before
CONFIRM_S = 60        # after a confirmation, how long the read-back may lag before the write counts as refused
MAX_REFUSED = 3       # refused restore attempts before the automatic retries stop
LOG_MAX = 30

ARMED = ("armed_1", "armed_2")
IDLE = ("ready_1", "ready_2") + ARMED                 # nothing written: cancelling ends it
RESTORE = ("restore_pending", "restore_on_launch", "restore_failed")
WRITTEN = ("applying", "active_2") + RESTORE           # a write may be in the system: recovery decides
FINAL = ("done", "cancelled", "expired")
STATES = IDLE + ("active_1",) + WRITTEN + FINAL
CTX_KEYS = ("build", "goal", "target", "fps_limit", "source")  # what session 2 must share with session 1
LASTING = ("expired", "no_session_1") + tuple(f"changed:{k}" for k in CTX_KEYS)


class Store:
    """trials.json: {appid: record}. Written atomically and synced to disk; an unreadable file is never
    overwritten (the original limits it may hold are needed to restore): the trial then abstains."""

    def __init__(self, path):
        self.path = Path(path)
        self.broken = False

    def load(self) -> dict:
        try:
            d = json.loads(self.path.read_text())
        except FileNotFoundError:
            return {}
        except (OSError, ValueError):
            self.broken = True
            return {}
        if not isinstance(d, dict):
            self.broken = True
            return {}
        self.broken = False
        return d

    def save(self, data: dict):
        if self.broken:
            raise OSError("trials.json unreadable: not overwritten")
        self.path.parent.mkdir(parents=True, exist_ok=True)
        tmp = self.path.with_suffix(".json.tmp")
        with open(tmp, "w") as f:
            f.write(json.dumps(data))
            f.flush()
            os.fsync(f.fileno())
        os.replace(tmp, self.path)
        try:
            fd = os.open(self.path.parent, os.O_RDONLY)
            try:
                os.fsync(fd)
            finally:
                os.close(fd)
        except OSError:
            pass


def window(fps: list, apu: list, w0: float, end: float) -> dict:
    """A session's valid window from w0 (seconds played) to its end, minute by minute: fps samples are the session's
    (performance.readings: the ones its verdict leaves out, as those just after waking up, aren't in it either), apu
    samples [played, watts], without the ones of that same moment (performance.waking). Only whole minutes count, also one left with nothing. Each minute: [fps (median of its
    readings), low (lowest), watts (mean) or None, FPS readings, APU readings]."""
    mins = max(0, int((end - w0) // 60))
    b = [[[], [], []] for _ in range(mins)]
    for x in performance.readings(fps, w0)[0]:
        k = int((x["at"] - w0) // 60)
        if 0 <= k < mins:
            b[k][0].append(x["fps"])
            b[k][1].append(x["low"] or 0)  # (without its low: as it was noted)
    woke = performance.waking(fps)
    for t, w in apu:
        k = int((t - w0) // 60) if t >= w0 and not any(a <= t < b for a, b in woke) else -1
        if 0 <= k < mins:
            b[k][2].append(w)
    out = []
    for f, lo, w in b:
        f = sorted(f)
        out.append([f[len(f) // 2] if f else None, min(lo) if lo else None,
                    round(sum(w) / len(w), 2) if w else None, len(f), len(w)])
    return {"min": mins, "b": out}


class Engine:
    def __init__(self, path, port, warmup_s: float = 240, now=time.time):
        self.store = Store(path)
        self.port = port
        self.warmup = warmup_s
        self.now = now
        self.lock = threading.RLock()
        self.rt: dict = {}  # appid -> the running session's trial state (memory only: a restart cuts the session)

    # ----- the record
    def _all(self) -> dict:
        """The records that are sound and can be told whose they are, kept where their game's is. Any other (damaged, a
        shortcut's from before games were noted, one under another game's id) stays in the file as it is, never acts and
        never keeps the rest from being read."""
        # (a part that says nothing, null, is as if it weren't there: what it can still put back, it does)
        return {k: {n: x for n, x in v.items() if x is not None or n not in ("restore", "log", "power", "next")}
                for k, v in self.store.load().items() if self._sound(k, v)}

    @classmethod
    def _sound(cls, key: str, v) -> bool:
        """An entry with the types and values this engine writes (what's missing is as from an earlier version)."""
        def num(x):
            return isinstance(x, (int, float)) and not isinstance(x, bool) and x == x and abs(x) < 1e15

        def opt(d, names, ok):
            return all(d.get(n) is None or ok(d[n]) for n in names)

        def part(d, name, inner=lambda d: True):
            return d.get(name) is None or (isinstance(d[name], dict) and inner(d[name]))
        if not isinstance(v, dict) or not isinstance(v.get("id"), str) or not v["id"] or not isinstance(v.get("state"), str) \
                or v["state"] not in STATES:
            return False
        appid, who = v.get("appid"), v.get("who")
        if not isinstance(appid, int) or isinstance(appid, bool) or not 0 < appid < 2**32:
            return False
        if appid < 2**31:
            if who is not None and who != f"steam:{appid}":
                return False
        elif not isinstance(who, str) or not who or who.startswith("steam:"):
            return False
        def own(d):  # a limit read or asked for with another game, or by another trial, isn't this one's
            return d.get("appid") in (None, appid) and d.get("tid") in (None, v["id"])
        return key == cls._key(appid, who) and v.get("mode") in ("auto", "manual") and isinstance(v.get("owner"), str) \
            and opt(v, ("expires", "created", "launches", "limit_a", "limit_b", "limit_b_choice"), num) \
            and opt(v, ("graphics", "next", "why"), lambda x: isinstance(x, str)) \
            and (v.get("next") is None or v["next"] in STATES) and opt(v, ("log",), lambda x: isinstance(x, list)) \
            and part(v, "session_a", lambda a: part(a, "ctx")) and part(v, "session_b") \
            and part(v, "power", lambda p: opt(p, ("sent_at", "confirmed_at", "failed", "applied_as"), num) and opt(p, ("seen",), lambda x: isinstance(x, list))
                     and part(p, "original", lambda o: num(o.get("value")) and own(o)) and part(p, "request", lambda r: num(r.get("value")) and num(r.get("req")) and own(r))
                     and part(p, "player")) \
            and part(v, "restore", lambda r: opt(r, ("refused", "attempts", "orig_reads"), num)
                     and part(r, "request", lambda q: num(q.get("value")) and num(q.get("req")) and opt(q, ("answered", "confirmed_at"), num))) \
            and (v["state"] not in ("applying",) or bool(v.get("power") and v["power"].get("original") and v["power"].get("request")))

    @staticmethod
    def _key(appid: int, who: str | None) -> str:
        """Where a game's record is: a Steam game's by its app id, as always; a shortcut's by its game too."""
        return str(int(appid)) if not who or who.startswith("steam:") else f"{int(appid)}@{who}"

    def _mine(self, rec: dict) -> bool:
        """The id stands for this record's game now. A record from before games were noted is a Steam game's own (its
        id is always the same game); a shortcut's can't be told, and stays as it is."""
        appid = int(rec["appid"])
        now = self.port.whose(appid)
        return now is not None and (rec.get("who") or f"steam:{appid}") == now

    def _of(self, appid: int, tid) -> dict | None:
        """The record of a trial by its own id, whatever game the app id stands for now."""
        found = [r for r in self._all().values() if r["id"] == tid and int(r["appid"]) == int(appid)] if tid else []
        return found[0] if len(found) == 1 else None  # (two with one id: neither can be told)

    def _emit(self, rec: dict, data: dict):
        """A notice for the panel: only of the game it's about."""
        if self._mine(rec):
            self.port.emit(int(rec["appid"]), data)

    def _save(self, rec: dict, note: str | None = None):
        d = self.store.load()
        key = self._key(rec["appid"], rec.get("who"))
        if key in d and not self._sound(key, d[key]):
            raise OSError("a damaged trial is kept there: not overwritten")  # (it may hold a limit to put back)
        if note:
            log = rec.setdefault("log", [])
            log.append([int(self.now()), rec["state"], note])
            del log[:-LOG_MAX]
        d[key] = rec
        self.store.save(d)

    def _set(self, rec: dict, state: str, note: str | None = None):
        rec["state"] = state
        self._save(rec, note or state)

    def get(self, appid: int) -> dict | None:
        """The trial of the game the id stands for now, any state (expiry applied)."""
        with self.lock:
            rec = self._all().get(self._key(appid, self.port.whose(int(appid))))
            if rec and not self._mine(rec):
                return None
            if rec and rec["state"] in IDLE and self.now() > (rec.get("expires") or 0):
                rec["why"] = "expired"
                try:
                    self._set(rec, "expired")
                except OSError:
                    pass
            return rec

    def records(self) -> list:
        with self.lock:
            return list(self._all().values())

    # ----- the player's actions
    def prepare(self, appid: int, *, offer: dict, ctx: dict | None = None, scene: str | None = None,
                confirmed: bool = False, limit_b: int | None = None) -> dict:
        """"Preparar partida N": arms the game's next session for the trial (creating the trial for session 1).
        offer (from main): {ok, why, mode: auto|manual, owner, graphics: readable|opaque}. ctx: the game's context
        now (session 2 must still be compatible with session 1)."""
        appid = int(appid)
        with self.lock:
            who = self.port.whose(appid)
            rec = self.get(appid)
            if self.store.broken:
                return {"ok": False, "why": "store"}
            if who is None:
                return {"ok": False, "why": "identity"}
            if rec is None and self._key(appid, who) in self.store.load():
                return {"ok": False, "why": "store"}  # its record is damaged: it stays, for whoever can read it
            if rec and rec["state"] not in FINAL:
                if rec["state"] in ARMED:
                    return {"ok": True, "trial": rec}
                if rec["state"] == "ready_1":
                    self._set(rec, "armed_1", "prepare 1")
                    return {"ok": True, "trial": rec}
                if rec["state"] == "ready_2":
                    why = self._incompatible(rec, ctx) or self._limit_b_why(rec)
                    if why:
                        return {"ok": False, "why": why, "trial": rec}
                    if rec.get("graphics") == "opaque" and not confirmed:
                        return {"ok": False, "why": "confirm", "trial": rec}  # vouched for again, for this session
                    self._set(rec, "armed_2", "prepare 2")
                    return {"ok": True, "trial": rec}
                return {"ok": False, "why": "busy", "trial": rec}
            if not offer.get("ok"):
                return {"ok": False, "why": offer.get("why") or "not_offered"}
            if offer.get("graphics") == "opaque" and not confirmed:
                return {"ok": False, "why": "confirm"}  # unreadable graphics: only the player can vouch for them
            lo, hi, step = self.port.limits()
            if limit_b is not None and (lo is None or hi is None):
                return {"ok": False, "why": "context"}
            if limit_b is not None and not (lo <= int(limit_b) <= hi):
                return {"ok": False, "why": "limit_b"}
            now = int(self.now())
            rec = {"id": secrets.token_hex(8), "appid": appid, "who": who, "state": "armed_1", "created": now,
                   "expires": now + VALID_S, "mode": offer.get("mode"), "owner": offer.get("owner"),
                   "graphics": offer.get("graphics"), "confirmed": bool(confirmed),
                   "scene": (str(scene)[:80] if scene else None),
                   "limit_b_choice": int(limit_b) if limit_b is not None else None,
                   "limit_a": None, "limit_b": None, "session_a": None, "session_b": None, "result": None,
                   "power": {}, "restore": {"refused": 0}, "launches": 0, "why": None}
            self._save(rec, "prepare 1")
            return {"ok": True, "trial": rec}

    def set_limit(self, appid: int, watts: int) -> dict:
        """The second limit, before session 2 is written: within the device's range and below the first."""
        with self.lock:
            rec = self.get(appid)
            if not rec or rec["state"] not in ("armed_1", "ready_1", "active_1", "ready_2", "armed_2"):
                return {"ok": False, "why": "state"}
            lo, hi, step = self.port.limits()
            w = int(watts)
            if lo is None or hi is None:
                return {"ok": False, "why": "context"}
            if not (lo <= w <= hi) or (rec.get("limit_a") is not None and w >= rec["limit_a"]):
                return {"ok": False, "why": "limit_b"}  # within the device's range and below the first
            rec["limit_b_choice"] = w
            if rec.get("limit_a") is not None:
                rec["limit_b"] = w
            self._save(rec, f"limit_b {w}")
            return {"ok": True, "trial": rec}

    def cancel(self, appid: int, trigger: str) -> dict:
        """Cancel from any state. Before anything was written it just ends; from "applying" on, the limit may be
        the second one: recovery decides from what is read."""
        with self.lock:
            rec = self.get(appid)
            if not rec or rec["state"] in FINAL:
                return {"ok": False, "why": "state"}
            rt = self.rt.get(int(appid))
            if rt and rt["id"] == rec["id"]:
                rt["cut"] = "cancelled"
            if rec["state"] in WRITTEN:
                rec["next"] = "cancelled"
                if rec["state"] in ("applying", "active_2"):
                    self._set(rec, "restore_pending", "cancel")
                self._recover(rec, trigger)
            else:
                self._set(rec, "cancelled", "cancel")
            return {"ok": True, "trial": rec}

    def keep(self, appid: int) -> dict:
        """The manual way out of a restoration that can't be done: the player keeps the value the game has (or set
        their own in Steam's Performance menu). Ends the notice; nothing is written."""
        with self.lock:
            rec = self.get(appid)
            if not rec or rec["state"] not in RESTORE:
                return {"ok": False, "why": "state"}
            rec["restore"].update(result="kept", at=int(self.now()))
            self._finish(rec, "kept by the player")
            return {"ok": True, "trial": rec}

    def retry(self, appid: int) -> dict:
        """Manual retry of a restoration (also after the automatic ones stopped)."""
        with self.lock:
            rec = self.get(appid)
            if not rec or rec["state"] not in RESTORE:
                return {"ok": False, "why": "state"}
            self._recover(rec, f"manual:{int(self.now() * 1000)}")
            return {"ok": True, "trial": rec}

    # ----- the game's life
    def start(self, trigger: str, running: set):
        """Plugin start (also after a power-off): every record is settled first. A session that was running is cut
        short; a write that may be in the system goes to recovery (now if the game runs, else on its launch). One that
        can't be settled never keeps another's limit from being put back."""
        with self.lock:
            failed = None
            for rec in self.records():
                try:
                    self._settle(rec, trigger, running)
                except Exception as e:  # noqa: BLE001
                    failed = failed or e
            if failed:
                raise failed  # said once the rest is done

    def _settle(self, rec: dict, trigger: str, running: set):
        st = rec["state"]
        if st == "active_1":
            rec["why"] = "cut"
            self._set(rec, "ready_1", "cut by a restart")
        elif st in ("applying", "active_2"):
            rec["why"] = "cut"
            rec["session_b"] = {"ok": False, "why": "cut"}  # cut short: never counts
            rec.setdefault("next", self._next_after_b(rec, False))
            self._set(rec, "restore_pending", "cut by a restart")
        if rec["state"] in RESTORE and int(rec["appid"]) not in running:
            self._recover(rec, trigger)

    def launch(self, appid: int, ctx: dict | None, trigger: str) -> dict | None:
        """The game opened. → the session's trial tag ({id, n}) when it joins the trial (armed before it opened)."""
        appid = int(appid)
        with self.lock:
            for other in list(self.rt):
                if other != appid:
                    self.rt[other]["cut"] = "other_game"  # two games: neither profile can be read, nor measured
            rec = self.get(appid)
            if not rec or rec["state"] in FINAL:
                return None
            rec["launches"] = int(rec.get("launches") or 0) + 1
            rt = {"id": rec["id"], "n": None, "trigger": trigger, "w0": None, "limit": None, "moved": False,
                  "cut": None, "notified": False}
            st = rec["state"]
            if st == "armed_1":
                rt["n"] = 1
                self._set(rec, "active_1", "launch 1")
            elif st == "armed_2":
                why = self._incompatible(rec, ctx) or self._limit_b_why(rec)
                if why:
                    rec["why"] = why
                    # a lasting change (or 7 days) ends session 1; a passing state (a limit still on its way to
                    # Steam, context unreadable) only skips this launch
                    self._set(rec, "expired" if why in LASTING else "ready_2", f"launch 2: {why}")
                    return None
                rt["n"] = 2
                self._save(rec, "launch 2")
            elif st in RESTORE:
                self._save(rec, "launch (restore)")
            else:
                self._save(rec)
                return None
            self.rt[appid] = rt
            return {"id": rec["id"], "n": rt["n"]} if rt["n"] else None

    def tick(self, appid: int, played: float, alone: bool) -> list:
        """Every watcher tick while the game runs: the original limit read and the write (session 2), the
        confirmation's read-back, the valid window, recovery. → events for the panel."""
        appid = int(appid)
        ev: list = []
        with self.lock:
            rec = self.get(appid)
            rt = self.rt.get(appid)
            if not rec or not rt or rt["id"] != rec["id"] or not alone or played < LOAD_S:
                return ev
            st = rec["state"]
            if st in RESTORE or (st in ("applying", "active_2") and rt.get("cut")):
                if st in ("applying", "active_2"):
                    rec.setdefault("next", self._next_after_b(rec, False))
                    self._set(rec, "restore_pending", rt["cut"])
                self._recover(rec, rt["trigger"])
                return ev
            n = rt["n"]
            if n == 2 and st == "armed_2" and rec["mode"] == "auto":
                self._write_b(rec, rt)
                return ev
            if n == 2 and st == "applying":
                self._read_back(rec, rt)
                return ev
            if n == 2 and st == "armed_2" and rec["mode"] == "manual":
                self._set(rec, "active_2", "manual session 2")
                st = "active_2"
            if (n == 1 and st == "active_1") or (n == 2 and st == "active_2"):
                v = self.port.read(appid)
                if v is None:
                    return ev
                if rt["w0"] is None:
                    want = rec.get("limit_b") if (n == 2 and rec["mode"] == "auto") else None
                    if played >= self.warmup and (want is None or v == want):
                        rt["w0"], rt["limit"] = played, v
                        ev.append({"kind": "window", "n": n, "limit": v})
                elif v != rt["limit"]:
                    rt["moved"] = True  # the effective limit moved while measuring
                if rt["w0"] is not None and not rt["notified"] and played - rt["w0"] >= WINDOW_MIN * 60:
                    rt["notified"] = True
                    ev.append({"kind": "window_10", "n": n})
                    self.port.emit(appid, {"kind": "window_10", "n": n, "id": rec["id"]})
            return ev

    def _write_b(self, rec: dict, rt: dict):
        """Session 2: read the effective limit and its owner, save them with the request, then send it."""
        appid = int(rec["appid"])
        owner = self.port.owner(appid)
        if owner != rec["owner"]:
            rec["why"] = "owner"
            self._set(rec, "expired", f"owner now {owner}")
            return
        if not self.port.settled(appid):
            return  # SweetSpot's own limit for the game still on its way: the original isn't known yet
        v = self.port.read(appid)
        if v is None:
            return
        b = rec["limit_b"]
        if v <= b:
            rec["why"] = "limit_b"  # the player's limit is already at or below the second one
            rt["cut"] = "limit_b"
            self._set(rec, "ready_2", f"original {v} not above {b}")
            return
        takes = self._allowed(v, b)
        if takes is None:
            return  # what it takes can't be read now: looked at again at the next tick
        if not takes:
            rec["why"] = rt["cut"] = "range"  # what couldn't be put back as it is isn't changed
            self._set(rec, "ready_2", f"original {v} or {b} outside what the console takes now")
            return
        req = secrets.randbelow(1 << 30) + 1
        rec["power"] = {"original": {"value": v, "owner": owner, "appid": appid, "read_at": int(self.now())},
                        "request": {"value": b, "req": req, "appid": appid, "tid": rec["id"]},
                        "sent_at": None, "confirmed_at": None, "read_back": None, "failed": None}
        self._set(rec, "applying", f"original {v}, request {b}")  # on disk before anything is written
        self._send(rec, {"tid": rec["id"], "req": req, "watts": b, "owner": owner, "expect": [v]})
        if rec["state"] == "applying" and rec["power"]["sent_at"] is None:
            rec["power"]["sent_at"] = int(self.now())
            self._save(rec)

    def _send(self, rec: dict, msg: dict):
        # asked again right before anything leaves. The second limit only if the original fits too, by the same reading: it
        # has to go back afterwards. To put the original back, only it: the second one may no longer fit
        need = [msg.get("watts")] + ([] if msg.get("restore") else [((rec.get("power") or {}).get("original") or {}).get("value")])
        if not self._mine(rec) or not self._allowed(*need, fresh=True):
            self._void(rec, msg.get("req"))
            return
        out = self.port.send(int(rec["appid"]), msg)
        if isinstance(out, dict):
            self.answer(int(rec["appid"]), out)
            fresh = self._of(rec["appid"], rec["id"])
            if fresh:  # the answer saved its own copy: carry on from it
                rec.clear()
                rec.update(fresh)

    def _read_back(self, rec: dict, rt: dict):
        p = rec["power"]
        if not p.get("confirmed_at"):
            return  # no answer yet: never closed by a timeout
        v = self.port.read(int(rec["appid"]))
        if v is None:
            return
        if v == p["request"]["value"]:
            p["read_back"] = {"value": v, "at": int(self.now())}
            self._set(rec, "active_2", f"read back {v}")
            return
        seen = p.setdefault("seen", [])
        if v not in seen:
            seen.append(v)  # every value read since the confirmation
        if self.now() - p["confirmed_at"] >= CONFIRM_S:
            # Confirmed, but the system holds something else. It is SweetSpot's own write, as the system rounded it,
            # only with proof: nothing but the original (not applied yet) and this one value read since, within one
            # device step of the request, and no change by the player noted. Otherwise it is someone else's: kept
            orig, b = p["original"]["value"], p["request"]["value"]
            _, _, step = self.port.limits()
            mine = v != orig and abs(v - b) < step and set(seen) <= {orig, v} and not p.get("player")
            if mine:
                p["applied_as"] = v
            rec["why"] = "refused" if v == orig else ("not_applied" if mine else "changed")
            rt["cut"] = rec["why"]
            rec["next"] = self._next_after_b(rec, False)
            self._set(rec, "restore_pending", f"read back {v} after confirmation")
            self._recover(rec, rt["trigger"])

    def answer(self, appid: int, d: dict) -> bool:
        """The system's answer to a request: counted only for this game's trial, its id and the request's number,
        once. → whether it was taken."""
        with self.lock:
            rec = self._of(appid, d.get("tid")) if isinstance(d, dict) else None
            if not rec or d.get("req") is None:
                return False
            p, rs = rec.get("power") or {}, rec.get("restore") or {}
            req = d["req"]
            if d.get("voided"):
                return self._void(rec, req)
            if rec["state"] == "applying" and (p.get("request") or {}).get("req") == req \
                    and not p.get("confirmed_at") and not p.get("failed"):
                if d.get("failed"):
                    p["failed"] = int(self.now())
                    rec["why"] = "refused"
                    rt = self.rt.get(int(appid))
                    if rt and rt["id"] == rec["id"]:
                        rt["cut"] = "refused"
                    rec["next"] = self._next_after_b(rec, False)
                    # refused, but it may have been partly applied: recovery reads before deciding
                    self._set(rec, "restore_pending", "write refused")
                    return True
                if d.get("watts") != p["request"]["value"]:
                    return False
                p["confirmed_at"] = int(self.now())
                if isinstance(d.get("before"), dict):
                    p["before"] = d["before"]  # Steam's own values before the write, put back on restore
                self._save(rec, "confirmed")
                return True
            if rec["state"] in RESTORE and (p.get("request") or {}).get("req") == req \
                    and not p.get("confirmed_at") and not p.get("failed"):
                # the second limit's write answered late: it is (or was) in the profile; recovery reads first
                if d.get("failed"):
                    p["failed"] = int(self.now())
                else:
                    p["confirmed_at"] = int(self.now())
                self._save(rec, "late answer to the write")
                return True
            q = rs.get("request") or {}
            if rec["state"] in RESTORE and q.get("req") == req and not q.get("answered"):
                q["answered"] = int(self.now())
                if d.get("failed") or d.get("watts") != q.get("value"):
                    rs["refused"] = int(rs.get("refused") or 0) + 1
                    self._set(rec, "restore_failed", "restore refused")
                    self._emit(rec, {"kind": "restore_failed", "id": rec["id"]})
                    return True
                q["confirmed_at"] = int(self.now())
                self._save(rec, "restore confirmed")
                return True
            return False

    def _current(self, rec: dict, req) -> tuple:
        """The request that stands now for this trial: ("write" | "restore", its record, values expected in the
        system before it is written) or (None, None, None)."""
        p, rs = rec.get("power") or {}, rec.get("restore") or {}
        w, q = p.get("request") or {}, rs.get("request") or {}
        if rec["state"] == "applying" and w.get("req") == req and not p.get("confirmed_at") and not p.get("failed"):
            return "write", w, {p["original"]["value"]}
        if rec["state"] in RESTORE and q.get("req") == req and not q.get("answered"):
            ours = {w.get("value"), p.get("applied_as")} - {None}
            unsure = bool(w) and not p.get("confirmed_at") and not p.get("failed")
            return "restore", q, ours | ({p["original"]["value"]} if unsure else set())
        return None, None, None

    def check(self, appid: int, d: dict) -> bool:
        """Asked by the writer right before it writes a queued request: it still stands (this game, this trial,
        this request number and value, nothing answered since), the power owner is still the one the original was
        read from, no change by the player was noted since, and the system holds what is expected before it (the
        original before the second limit; SweetSpot's own value, or the original while the write may still be
        queued, before a restore), the console takes it (and the original, before the second limit), and the id still stands for this trial's game. Otherwise it is voided: never written."""
        with self.lock:
            rec = self._of(appid, d.get("tid")) if isinstance(d, dict) else None
            if not rec:
                return False
            kind, r, expect = self._current(rec, d.get("req"))
            p = rec.get("power") or {}
            ok = self._mine(rec) and kind is not None and d.get("watts") == r.get("value") \
                and self._allowed(d.get("watts"), *([] if kind == "restore" else [(p.get("original") or {}).get("value")]), fresh=True) is True \
                and self.port.owner(int(appid)) == (p.get("original") or {}).get("owner") \
                and not (kind == "write" and p.get("player")) \
                and self.port.read(int(appid)) in expect
            if not ok and kind is not None and d.get("watts") == r.get("value"):
                self._void(rec, d.get("req"))  # the standing request itself no longer stands: never written
            return ok

    def _void(self, rec: dict, req) -> bool:
        """A request refused before it was written (it no longer stood): nothing was written by it."""
        kind, r, _ = self._current(rec, req)
        if kind is None:
            return False
        r["voided"] = int(self.now())
        if kind == "write":
            p = rec["power"]
            p["failed"] = int(self.now())  # proven not written
            rec["why"] = rec.get("why") or "voided"
            rt = self.rt.get(int(rec["appid"]))
            if rt and rt["id"] == rec["id"]:  # (another game's session may be running under the same id)
                rt["cut"] = rt.get("cut") or "voided"
            rec["next"] = self._next_after_b(rec, False)
            self._set(rec, "restore_pending", "write voided before writing")
        else:
            r["answered"] = int(self.now())
            self._save(rec, "restore voided before writing")  # not a refusal: the next trigger reads again
        return True

    def note_player(self, appid: int, watts) -> None:
        """The player moved Steam's power limit for this game (src/steamperf.ts): from now on a value read that isn't
        SweetSpot's own is theirs, and a queued write of SweetSpot's no longer stands."""
        with self.lock:
            rec = self.get(appid)
            if not rec or rec["state"] not in WRITTEN:
                return
            p = rec.setdefault("power", {})
            p["player"] = {"value": watts, "at": int(self.now())}
            self._save(rec, f"player set {watts}")
            # whatever of SweetSpot's stands now (the write, or a restore) is voided here, in the engine: a drop
            # to the frontend may be late or lost, and check() must already refuse it
            for req in ((p.get("request") or {}).get("req"), ((rec.get("restore") or {}).get("request") or {}).get("req")):
                if req is not None and self._current(rec, req)[0] is not None:
                    self._void(rec, req)
            self.port.drop(int(appid), rec["id"])

    def close(self, appid: int, ses: dict | None) -> dict | None:
        """The game closed. ses (from main): {n, ok, why, limit, at, sid} for a trial session. Session 1 valid →
        ready for session 2; session 2 → recovery, then done (valid) or ready to repeat only session 2."""
        appid = int(appid)
        with self.lock:
            rt = self.rt.pop(appid, None)
            rec = self._of(appid, rt["id"]) if rt else self.get(appid)  # (the session's own, whatever the id is now)
            if rt and rec and not self._mine(rec):
                ses = {**(ses or {}), "ok": False, "why": "changed:game"}
            if not rec or not rt or rt["id"] != rec["id"]:
                return rec
            st, n = rec["state"], rt["n"]
            if n == 1 and st == "active_1":
                if ses and ses.get("ok"):
                    rec["session_a"] = {k: ses.get(k) for k in ("at", "sid", "limit", "ctx", "win_min", "fps", "w")}
                    rec["limit_a"] = ses["limit"]
                    rec["expires"] = int(self.now()) + VALID_S
                    lo, _, step = self.port.limits()
                    ch = rec.get("limit_b_choice")
                    rec["limit_b"] = ch if ch is not None and ch < rec["limit_a"] else max(lo or 0, rec["limit_a"] - step)
                    rec["why"] = "range" if rec.get("mode") == "auto" and self._allowed(rec["limit_a"]) is False \
                        else None if rec["limit_b"] < rec["limit_a"] else "limit_b"
                    self._set(rec, "ready_2", "session 1 valid")
                else:
                    rec["why"] = (ses or {}).get("why") or rt.get("cut") or "invalid"
                    self._set(rec, "ready_1", f"session 1 not valid: {rec['why']}")
            elif n == 2 and st in RESTORE:
                # refused or changed while playing: already restoring; the close is another chance to read
                rec["session_b"] = {k: (ses or {}).get(k) for k in ("at", "sid", "limit", "win_min")}
                rec["session_b"].update(ok=False, why=rec.get("why") or rt.get("cut") or "invalid")
                self._save(rec, "session 2 closed while restoring")
                self._recover(rec, f"close:{rt['trigger']}")
            elif n == 2 and st in ("armed_2", "applying", "active_2"):
                ok = bool(ses and ses.get("ok")) and not rt.get("cut")
                rec["session_b"] = {k: (ses or {}).get(k) for k in ("at", "sid", "limit", "win_min", "fps", "w")}
                rec["session_b"].update(ok=ok, why=None if ok else ((ses or {}).get("why") or rt.get("cut")))
                if ok:
                    rec["result"] = ses.get("result")
                rec.setdefault("next", self._next_after_b(rec, ok))
                if not ok and rec["next"] != "cancelled":
                    rec["next"] = self._next_after_b(rec, False)
                if st == "armed_2" or rec["mode"] == "manual":
                    # nothing written (manual, or the original was never read): nothing to restore
                    self._finish(rec, "session 2 closed" if st != "armed_2" else "session 2 not started")
                else:
                    self._set(rec, "restore_pending", "session 2 closed")
                    self._recover(rec, f"close:{rt['trigger']}")
            return rec

    def live(self, appid: int, played: float) -> dict | None:
        rt = self.rt.get(int(appid))
        if not rt or not rt.get("n"):
            return None
        return {"n": rt["n"], "valid_s": max(0, round(played - rt["w0"])) if rt["w0"] is not None else 0,
                "needed_s": WINDOW_MIN * 60, "limit": rt["limit"], "moved": rt["moved"], "cut": rt["cut"],
                "started": rt["w0"] is not None}

    def session(self, appid: int) -> dict | None:
        """The running session's window, for main's record at the close."""
        rt = self.rt.get(int(appid))
        return dict(rt) if rt else None

    # ----- recovery
    def _recover(self, rec: dict, trigger: str):
        """Read the effective value first: the original → done; the second limit → send the original (once per
        trigger, at most MAX_REFUSED refused automatic attempts); anything else → a later change, kept; unreadable
        → when the game next opens. Never by timeout; never over Panel de Control; never for another game: with the id
        standing for one, the limit read and the profile are that one's, so it waits for its own."""
        appid = int(rec["appid"])
        if not self._mine(rec):
            return
        rs = rec.setdefault("restore", {"refused": 0})
        p = rec.get("power") or {}
        orig = (p.get("original") or {}).get("value")
        req_b = (p.get("request") or {}).get("value")
        if rec.get("mode") != "auto" or orig is None or req_b is None:
            # nothing was written (manual variant, or no request saved before a cut): nothing to put back
            rs.update(result="nothing_written", at=int(self.now()))
            return self._finish(rec, "nothing to restore")
        said = rs.get("why") if rec["state"] == "restore_failed" else None
        if not (isinstance(orig, int) and isinstance(req_b, int) and req_b < orig):
            return self._cannot(rec, "value", said)  # not what a trial leaves: the first is always above the second
        now_owner = self.port.owner(appid)
        if now_owner != (p.get("original") or {}).get("owner"):
            # another controller now (Panel de Control, or the helper instead of Steam, or the reverse): its values
            # say nothing about the game's limit where SweetSpot wrote it, and it is never written through: wait
            why = "panel" if now_owner == "panel" else "owner"
            if rs.get("why") != why or rec["state"] != "restore_pending":
                rs["why"] = why
                self._set(rec, "restore_pending", f"owner now {now_owner}")
                self._emit(rec, {"kind": "restore_" + why, "id": rec["id"], "owner": now_owner})
            return
        v = self.port.read(appid)
        if v is None and rec["state"] == "restore_failed" and rs.get("why") in ("range", "value"):
            return  # the player already knows, and it's looked at again when it can be read
        if v is None:
            if rec["state"] != "restore_on_launch" or rs.get("why") != "launch":
                rs["why"] = "launch"
                self._set(rec, "restore_on_launch", f"unreadable ({trigger})")
                self._emit(rec, {"kind": "restore_on_launch", "id": rec["id"]})
            return
        rs["value"] = v
        rs.pop("why", None)
        q = rs.get("request") or {}
        # The second limit's write sent and never answered (nor superseded by a confirmed restore) may still land:
        # the original read now proves nothing. The restore is sent anyway (it replaces the queued write); only
        # its confirmation, or the original read at MAX_REFUSED launches with nothing landing, settles it
        unsure = bool(p.get("request")) and not p.get("confirmed_at") and not p.get("failed") \
            and not q.get("confirmed_at")
        if v == orig and (not unsure or int(rs.get("orig_reads") or 0) >= MAX_REFUSED):
            rs.update(result="restored", at=int(self.now()), verified=v)
            self._emit(rec, {"kind": "restored", "id": rec["id"], "value": v})
            return self._finish(rec, f"read {v}: original")
        ours = {req_b, p.get("applied_as")} - {None}  # what SweetSpot's own write was read back as
        if p.get("player") and v == p["player"].get("value"):
            ours = set()  # the player set this very value since (even the second limit): theirs, kept
        if v != orig and v not in ours:
            rs.update(result="changed", skipped="changed", at=int(self.now()))
            self.port.drop(appid, rec["id"])  # whatever of SweetSpot's is still queued no longer stands
            self._emit(rec, {"kind": "kept", "id": rec["id"], "value": v})
            return self._finish(rec, f"read {v}: changed by someone else, kept")
        if q and not q.get("answered") and q.get("launch") == rec.get("launches"):
            return  # an attempt is on its way in this launch (whatever the trigger): one at a time
        if q and q.get("trigger") == trigger:
            if q.get("confirmed_at") and not q.get("stale") and self.now() - q["confirmed_at"] >= CONFIRM_S:
                rs["refused"] = int(rs.get("refused") or 0) + 1
                q["stale"] = True
                self._set(rec, "restore_failed", f"read {v} after the restore was confirmed")
                self._emit(rec, {"kind": "restore_failed", "id": rec["id"]})
            return  # this trigger's attempt is on its way (or already refused): once per trigger
        manual = trigger.startswith("manual:")
        if not manual and int(rs.get("refused") or 0) >= MAX_REFUSED:
            if not rs.get("auto_stopped") or rec["state"] != "restore_failed":
                rs["auto_stopped"] = True
                self._set(rec, "restore_failed", "automatic retries stopped")
                self._emit(rec, {"kind": "restore_failed", "id": rec["id"], "auto_stopped": True})
            return
        takes = self._allowed(orig)
        if takes is None:
            rs.update({"why": said} if said else {})
            return  # what it takes can't be read now: nothing is written nor decided, and it's looked at again
        if not takes:
            if v == orig and rs.get("orig_launch") != rec.get("launches"):
                # it's already there: seen in enough launches with nothing landing, it's settled (above)
                rs.update(orig_launch=rec.get("launches"), orig_reads=int(rs.get("orig_reads") or 0) + 1)
                self._save(rec)
            return self._cannot(rec, "range", said)  # looked at again each time: the console may take it later
        req = secrets.randbelow(1 << 30) + 1
        # the verified original, never Steam's values cached at the write (they may say otherwise)
        expect = sorted(ours | ({orig} if unsure else set()))
        msg = {"tid": rec["id"], "req": req, "watts": orig, "restore": True, "owner": now_owner, "expect": expect}
        rs["request"] = {"value": orig, "req": req, "trigger": trigger, "sent_at": None,
                         "launch": rec.get("launches")}
        rs["attempts"] = int(rs.get("attempts") or 0) + 1
        if v == orig:
            rs["orig_reads"] = int(rs.get("orig_reads") or 0) + 1
        st = rec["state"] if rec["state"] in RESTORE else "restore_pending"
        if st == "restore_on_launch":
            st = "restore_pending"
        self._set(rec, st, f"read {v}: sending {orig} ({trigger})")  # on disk before the write
        self._send(rec, msg)
        q = (rec.get("restore") or {}).get("request") or {}  # (the answer may have saved a fresh copy)
        if rec["state"] in RESTORE and q and q.get("sent_at") is None and not q.get("answered"):
            q["sent_at"] = int(self.now())
            self._save(rec)

    def _cannot(self, rec: dict, why: str, said: str | None):
        """The limit can't be put back safely: nothing is written, what's known of it stays, and the player is told once
        (they can try again, or keep the limit there is)."""
        rec["restore"]["why"] = why
        if said != why:
            self._set(rec, "restore_failed", f"nothing written: {why}")
            self._emit(rec, {"kind": "restore_failed", "id": rec["id"]})

    def _finish(self, rec: dict, note: str):
        self.port.drop(int(rec["appid"]), rec["id"])  # nothing of this trial stays queued in the writer
        nxt = rec.pop("next", None) or ("done" if (rec.get("session_b") or {}).get("ok") else
                                        self._next_after_b(rec, False))
        if nxt == "ready_2" and self._a_expired(rec):
            nxt = "expired"
        if nxt in ("ready_2",):
            if rec.get("power"):
                rec["last_restore"] = {"original": (rec["power"].get("original") or {}).get("value"),
                                       **{k: rec.get("restore", {}).get(k) for k in ("result", "value", "verified")}}
            rec["power"], rec["restore"] = {}, {"refused": 0}  # repeat only session 2, from a clean slate
        self._set(rec, nxt, note)
        self._emit(rec, {"kind": "state", "id": rec["id"], "state": nxt})

    def _a_expired(self, rec: dict) -> bool:
        return not rec.get("session_a") or self.now() > (rec.get("expires") or 0)

    def _next_after_b(self, rec: dict, ok: bool) -> str:
        if rec.get("next") == "cancelled":
            return "cancelled"
        if ok:
            return "done"
        return "expired" if self._a_expired(rec) else "ready_2"

    def _incompatible(self, rec: dict, ctx: dict | None) -> str | None:
        """Session 1 no longer serves: older than 7 days, or the game build, priority, FPS target, FPS limit or
        power owner changed since."""
        a = rec.get("session_a")
        if not a:
            return "no_session_1"
        if self.now() > (rec.get("expires") or 0):
            return "expired"
        if ctx is None:
            return "context"
        if (ctx.get("fps_limit") or {}).get("source") == "pending":
            return "pending"
        for k in CTX_KEYS:
            if (a.get("ctx") or {}).get(k) != ctx.get(k):
                return f"changed:{k}"
        return None

    def _allowed(self, *watts, fresh: bool = False) -> bool | None:
        """Limits this console takes right now, exactly as they are: all of them, by one same reading. None: what it takes
        can't be read now."""
        lo, hi, _ = self.port.limits(fresh)
        if not all(isinstance(w, int) and not isinstance(w, bool) for w in watts):
            return False
        return None if lo is None or hi is None else all(lo <= w <= hi for w in watts)

    def _limit_b_why(self, rec: dict) -> str | None:
        lo, hi, _ = self.port.limits()
        a, b = rec.get("limit_a"), rec.get("limit_b")
        if rec.get("mode") == "manual":
            return None
        if lo is None or hi is None:
            return "context"  # a passing state: it can't be read now
        if a is not None and not self._allowed(a):
            return "range"  # it couldn't be put back
        if a is None or b is None or not (lo <= b < a) or b > hi:
            return "limit_b"
        return None


def view(rec: dict | None, live: dict | None = None) -> dict | None:
    """What the panel may show of a trial (U2.3 builds its screens on it)."""
    if not rec:
        return None
    rs = rec.get("restore") or {}
    p = rec.get("power") or {}
    return {"id": rec["id"], "state": rec["state"], "mode": rec.get("mode"), "graphics": rec.get("graphics"),
            "confidence": "high" if rec.get("graphics") == "readable" else "low", "scene": rec.get("scene"),
            "next_session": 2 if rec.get("session_a") else 1, "limit_a": rec.get("limit_a"),
            "limit_b": rec.get("limit_b") if rec.get("limit_b") is not None else rec.get("limit_b_choice"),
            "expires": rec.get("expires"), "why": rec.get("why"),
            "session_a": rec.get("session_a"), "session_b": rec.get("session_b"), "result": rec.get("result"),
            "original": (p.get("original") or {}).get("value"),
            "restore": {"result": rs.get("result"), "value": rs.get("value"), "refused": int(rs.get("refused") or 0),
                        "auto_stopped": bool(rs.get("auto_stopped")), "why": rs.get("why")},
            "last_restore": rec.get("last_restore"),
            "owner": rec.get("owner"),  # the trial's controller (the offer's may change since)
            # manual: SweetSpot wrote nothing, the player set session 2's limit; once session 2 began and the trial
            # ended, was cut or cancelled, they are reminded to put theirs back (and Panel de Control's Auto-TDP)
            "remind": rec.get("mode") == "manual" and rec["state"] in FINAL + ("ready_2",)
            and (rs.get("result") == "nothing_written" or bool(rec.get("session_b"))),
            "live": live}
