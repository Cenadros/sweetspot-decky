"""The controlled trial's engine (py_modules/advisor/trial.py, plan block U2.2), against a fake console.

Each test runs for both simulated devices' power ranges (ROG Ally X: 8-30 W in 2 W steps; Steam Deck LCD: 3-15 W
in 1 W steps). The fake console keeps the game's profile value: it is read only while the game runs alone (Steam
applies the profile when the game loads), Steam answers later (or never), SweetSpot's helper answers at once.
Interruptions: every record the engine saves is kept with the console's state at that moment; from each one a new
engine (a restart, or a power-off) must end with the original limit back, or the player's own later value kept,
and recovering again changes nothing."""

import copy
import json
import shutil
import sys
import tempfile
import traceback
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "py_modules"))
from advisor import evidence as E  # noqa: E402
from advisor import performance as P  # noqa: E402
from advisor import trial as T  # noqa: E402

TESTS = []
TMP = tempfile.tempdir = tempfile.mkdtemp(prefix="sweetspot-trials-")  # every test's folders, gone at the end
DEVICES = {"rog_ally_x": (8, 30, 2, 17), "steam_deck_lcd": (3, 15, 1, 12)}  # lo, hi, step, player's limit
A, OTHER = 1999990, 1999991


def test(f):
    TESTS.append(f)
    return f


def eq(a, b, msg=""):
    assert a == b, f"{msg}: {a!r} != {b!r}"


class Console:
    """The fake console behind the port."""

    def __init__(self, lo, hi, step, prof, owner="steam"):
        self.lo, self.hi, self.step = lo, hi, step
        self.prof = prof          # the game's power limit in its own profile
        self.running = False
        self.alone = True
        self.owner_ = owner
        self.apply = True         # Steam applies a write (else: refused without saying so)
        self.sent: list = []
        self.events: list = []
        self.snaps: list = []     # (record file, console value) at every save
        self.readable = True
        self.delay = False        # Steam writes later (the frontend waits for the game's profile): only the last
        self.queued = None        # request for the game is kept, as in src/steamperf.ts
        self.skew = 0             # what the system holds after a write, against what was asked (rounding)

    who = None                # a shortcut's game (None: not known); a Steam game's id is always the same one

    def whose(self, appid):
        return f"steam:{appid}" if appid < 2**31 else self.who

    def owner(self, appid):
        return self.owner_

    def read(self, appid):
        return self.prof if self.running and self.alone and self.readable else None

    def settled(self, appid):
        return True

    check = None              # the engine's check(), asked right before a queued write (as src/trialqueue.ts)
    dropped: list = []

    def send(self, appid, msg):
        self.sent.append(dict(msg))
        if self.owner_ == "helper":  # synchronous: the helper compares with what it expects, then writes
            if self.prof not in (msg.get("expect") or []):
                return {"tid": msg["tid"], "req": msg["req"], "voided": True}
            self._write(msg)
            return {"tid": msg["tid"], "req": msg["req"], **({"watts": msg["watts"]} if self.apply else {"failed": True})}
        if self.delay:
            self.queued = dict(msg)  # the frontend keeps the last request per game
            return None
        self._write(msg)
        return None

    def drop(self, appid, tid):
        self.dropped.append(tid)
        if self.queued and self.queued["tid"] == tid:
            self.queued = None

    def deliver(self):
        """The queued write is about to land: checked first, then written. → the answer Steam gives, or None."""
        msg, self.queued = self.queued, None
        if msg is None or (self.check and not self.check(A, msg)):
            return None
        self._write(msg)
        return {"tid": msg["tid"], "req": msg["req"], "watts": msg["watts"], "before": {"on": 1, "tdp": DEVICES_PROF[0]}}

    def _write(self, msg):
        if self.apply:
            b = msg.get("before") if msg.get("restore") else None
            self.prof = b["tdp"] if b and b.get("tdp") is not None and b.get("on") != 0 else msg["watts"]
            if not msg.get("restore"):
                self.prof += self.skew

    def emit(self, appid, data):
        self.events.append(data)

    blind = False             # what it takes can't be read now

    def limits(self, fresh=False):
        return (None, None, self.step) if self.blind else (self.lo, self.hi, self.step)


class Clock:
    def __init__(self):
        self.t = 1_800_000_000.0

    def __call__(self):
        return self.t


def engine(dev, owner="steam", path=None, con=None, clock=None):
    lo, hi, step, prof = DEVICES[dev]
    con = con or Console(lo, hi, step, prof, owner)
    clock = clock or Clock()
    path = path or Path(tempfile.mkdtemp(prefix="sweetspot-trial-")) / "trials.json"
    e = T.Engine(path, con, warmup_s=240, now=clock)
    con.check = e.check
    con.dropped = []
    save = e.store.save

    def spy(data):  # every save, with what the console holds at that moment
        save(data)
        con.snaps.append((path.read_text(), con.prof))
    e.store.save = spy
    return e, con, clock, path


OFFER = {"ok": True, "owner": "steam", "mode": "auto", "graphics": "readable"}
CTX = {"build": "100", "goal": "bateria", "target": 40, "fps_limit": {"value": 40, "source": "confirmed"},
       "source": "steam"}


def play(e, con, n_ticks=30, start=0, step=30):
    """The game runs alone: ticks every `step` seconds of play from `start`."""
    con.running = True
    for i in range(n_ticks):
        e.tick(A, start + i * step, True)


def session_1(e, con, clock, ok=True, ctx=CTX):
    e.launch(A, ctx, "launch:1")
    play(e, con, 40)  # 20 minutes
    w = e.session(A)
    con.running = False
    e.close(A, {"ok": ok, "why": None if ok else "coverage", "limit": w["limit"], "at": "d1", "sid": "s1",
                "ctx": ctx, "win_min": 15})
    clock.t += 3600


def steam_answer(e, con, last=True):
    m = con.sent[-1]
    return e.answer(A, {"tid": m["tid"], "req": m["req"], "watts": m["watts"],
                        "before": {"on": 1, "tdp": DEVICES_PROF[0]}})


DEVICES_PROF = [0]


def session_2(e, con, clock, answer=True, ok=True, trigger="launch:2"):
    e.launch(A, CTX, trigger)
    con.running = True
    e.tick(A, 40, True)  # the original is read and saved, then the request sent
    if answer and con.owner_ == "steam":
        steam_answer(e, con)
    for i in range(2, 45):
        clock.t += 30
        e.tick(A, 30 * i, True)
    con.running = False
    e.close(A, {"ok": ok, "limit": (e.session(A) or {}).get("limit"), "at": "d2", "sid": "s2", "win_min": 12,
                "result": {"comparable": True}} if ok else {"ok": False, "why": "coverage"})


def relaunch(e, con, clock, trigger, ticks=4):
    e.launch(A, CTX, trigger)
    con.running = True
    for i in range(ticks):
        clock.t += 30
        e.tick(A, 40 + 30 * i, True)
        if con.owner_ == "steam" and con.sent and e.get(A)["state"] in T.RESTORE:
            q = (e.get(A).get("restore") or {}).get("request") or {}
            if q and not q.get("answered") and con.sent[-1]["req"] == q["req"]:
                steam_answer(e, con)
    con.running = False
    e.close(A, None)


def per_device(f):
    def run():
        for dev in DEVICES:
            DEVICES_PROF[0] = DEVICES[dev][3]
            try:
                f(dev)
            except AssertionError as ex:
                raise AssertionError(f"[{dev}] {ex}") from None
    run.__name__ = f.__name__
    return test(run)


@per_device
def full_trial_restores_on_the_next_launch(dev):
    lo, hi, step, prof = DEVICES[dev]
    e, con, clock, path = engine(dev)
    eq(e.prepare(A, offer=OFFER)["ok"], True)
    eq(e.get(A)["state"], "armed_1")
    session_1(e, con, clock)
    r = e.get(A)
    eq((r["state"], r["limit_a"], r["limit_b"]), ("ready_2", prof, prof - step), "the device's own step below")
    eq(e.prepare(A, offer=OFFER, ctx=CTX)["ok"], True)
    session_2(e, con, clock)
    r = e.get(A)
    eq(r["state"], "restore_on_launch", "the game is closed: Steam applies its profile only when it loads")
    eq(con.prof, prof - step, "still the second limit in the game's profile")
    eq(r["session_b"]["ok"], True)
    relaunch(e, con, clock, "launch:3")
    r = e.get(A)
    eq((r["state"], con.prof, r["restore"]["result"], r["restore"]["verified"]), ("done", prof, "restored", prof))
    n = len(con.sent)
    relaunch(e, con, clock, "launch:4")
    eq(len(con.sent), n, "idempotent: nothing more is written")


@per_device
def the_original_is_saved_before_the_write(dev):
    lo, hi, step, prof = DEVICES[dev]
    e, con, clock, path = engine(dev)
    e.prepare(A, offer=OFFER)
    session_1(e, con, clock)
    e.prepare(A, offer=OFFER, ctx=CTX)
    seen = []
    send = con.send

    def check(appid, msg):
        seen.append(json.loads(path.read_text())[str(A)])
        return send(appid, msg)
    con.send = check
    e.launch(A, CTX, "launch:2")
    con.running = True
    e.tick(A, 10, True)
    eq(con.sent, [], "nothing before the game has loaded its profile")
    e.tick(A, 40, True)
    on_disk = seen[0]
    eq((on_disk["state"], on_disk["power"]["original"]["value"], on_disk["power"]["request"]["value"],
        on_disk["power"]["original"]["owner"]), ("applying", prof, prof - step, "steam"))
    eq(on_disk["power"]["request"]["tid"], on_disk["id"])


@per_device
def old_repeated_or_other_answers_confirm_nothing(dev):
    lo, hi, step, prof = DEVICES[dev]
    e, con, clock, path = engine(dev)
    e.prepare(A, offer=OFFER)
    session_1(e, con, clock)
    e.prepare(A, offer=OFFER, ctx=CTX)
    e.launch(A, CTX, "launch:2")
    con.running = True
    e.tick(A, 40, True)
    m = con.sent[-1]
    tid, req, w = m["tid"], m["req"], m["watts"]
    eq(e.answer(A, {"tid": tid, "req": req + 1, "watts": w}), False, "another request number")
    eq(e.answer(A, {"tid": "0" * 16, "req": req, "watts": w}), False, "another trial")
    eq(e.answer(OTHER, {"tid": tid, "req": req, "watts": w}), False, "another game")
    eq(e.answer(A, {"tid": tid, "req": req, "watts": w + 1}), False, "another value")
    eq(e.answer(A, {"tid": tid, "watts": w}), False, "unnumbered")
    eq(e.get(A)["power"]["confirmed_at"], None)
    eq(e.answer(A, {"tid": tid, "req": req, "watts": w}), True)
    eq(e.answer(A, {"tid": tid, "req": req, "watts": w}), False, "repeated")
    eq(e.answer(A, {"tid": tid, "req": req, "failed": True}), False, "a late failure after the confirmation")


@per_device
def a_write_without_answer_may_have_been_applied(dev):
    """No answer from Steam (lost), the game closes: never taken as "not applied". Next launch reads the second
    limit and puts the original back."""
    lo, hi, step, prof = DEVICES[dev]
    e, con, clock, path = engine(dev)
    e.prepare(A, offer=OFFER)
    session_1(e, con, clock)
    e.prepare(A, offer=OFFER, ctx=CTX)
    session_2(e, con, clock, answer=False, ok=False)
    r = e.get(A)
    eq((r["state"], r["session_b"]["ok"]), ("restore_on_launch", False))
    relaunch(e, con, clock, "launch:3")
    r = e.get(A)
    eq((r["state"], con.prof, r["last_restore"]["result"]), ("ready_2", prof, "restored"), "repeat only session 2")
    eq(r["session_a"]["sid"], "s1", "session 1 kept")


@per_device
def refused_write_goes_to_recovery_and_repeats_only_session_2(dev):
    lo, hi, step, prof = DEVICES[dev]
    e, con, clock, path = engine(dev)
    e.prepare(A, offer=OFFER)
    session_1(e, con, clock)
    e.prepare(A, offer=OFFER, ctx=CTX)
    con.apply = False
    e.launch(A, CTX, "launch:2")
    con.running = True
    e.tick(A, 40, True)
    m = con.sent[-1]
    e.answer(A, {"tid": m["tid"], "req": m["req"], "failed": True})
    e.tick(A, 70, True)  # recovery reads: still the original
    r = e.get(A)
    eq((r["state"], con.prof, r["why"]), ("ready_2", prof, "refused"))
    eq(len(con.sent), 1, "nothing written to restore what wasn't changed")


@per_device
def confirmed_but_not_applied_is_a_refusal(dev):
    lo, hi, step, prof = DEVICES[dev]
    e, con, clock, path = engine(dev)
    e.prepare(A, offer=OFFER)
    session_1(e, con, clock)
    e.prepare(A, offer=OFFER, ctx=CTX)
    con.apply = False
    e.launch(A, CTX, "launch:2")
    con.running = True
    e.tick(A, 40, True)
    steam_answer(e, con)
    e.tick(A, 50, True)
    eq(e.get(A)["state"], "applying", "the read-back may lag a little")
    clock.t += T.CONFIRM_S
    e.tick(A, 110, True)
    r = e.get(A)
    eq((r["state"], r["why"]), ("ready_2", "refused"))


@per_device
def cancel_while_playing_session_2_restores_now(dev):
    lo, hi, step, prof = DEVICES[dev]
    e, con, clock, path = engine(dev)
    e.prepare(A, offer=OFFER)
    session_1(e, con, clock)
    e.prepare(A, offer=OFFER, ctx=CTX)
    e.launch(A, CTX, "launch:2")
    con.running = True
    e.tick(A, 40, True)
    steam_answer(e, con)
    e.tick(A, 70, True)
    eq(e.get(A)["state"], "active_2")
    e.cancel(A, "cancel:1")
    steam_answer(e, con)  # the restore request's answer
    e.tick(A, 100, True)
    r = e.get(A)
    eq((r["state"], con.prof, r["restore"]["result"]), ("cancelled", prof, "restored"))
    con.running = False
    e.close(A, {"ok": True, "limit": prof - step, "win_min": 12})
    eq(e.get(A)["state"], "cancelled", "a cancelled session never counts")


@per_device
def cancel_during_applying_without_answer(dev):
    lo, hi, step, prof = DEVICES[dev]
    e, con, clock, path = engine(dev)
    e.prepare(A, offer=OFFER)
    session_1(e, con, clock)
    e.prepare(A, offer=OFFER, ctx=CTX)
    e.launch(A, CTX, "launch:2")
    con.running = True
    e.tick(A, 40, True)
    e.cancel(A, "cancel:1")  # the write was sent, no answer yet: it was applied here
    eq(con.sent[-1].get("restore"), True, "read the second limit: the original goes back")
    steam_answer(e, con)
    e.tick(A, 70, True)
    eq((e.get(A)["state"], con.prof), ("cancelled", prof))


@per_device
def a_later_change_by_the_player_is_kept(dev):
    lo, hi, step, prof = DEVICES[dev]
    e, con, clock, path = engine(dev)
    e.prepare(A, offer=OFFER)
    session_1(e, con, clock)
    e.prepare(A, offer=OFFER, ctx=CTX)
    session_2(e, con, clock)
    con.prof = lo + 1  # the player (or another plugin) set their own value in Steam since
    n = len(con.sent)
    relaunch(e, con, clock, "launch:3")
    r = e.get(A)
    eq((r["state"], con.prof, r["restore"]["result"], r["restore"]["value"]), ("done", lo + 1, "changed", lo + 1))
    eq(len(con.sent), n, "never written over")


@per_device
def never_writes_over_panel_de_control(dev):
    lo, hi, step, prof = DEVICES[dev]
    e, con, clock, path = engine(dev)
    e.prepare(A, offer=OFFER)
    session_1(e, con, clock)
    e.prepare(A, offer=OFFER, ctx=CTX)
    session_2(e, con, clock)
    con.owner_ = "panel"
    n = len(con.sent)
    relaunch(e, con, clock, "launch:3")
    r = e.get(A)
    eq((r["state"], r["restore"]["why"], len(con.sent)), ("restore_pending", "panel", n))
    con.owner_ = "steam"
    relaunch(e, con, clock, "launch:4")
    eq((e.get(A)["state"], con.prof), ("done", prof), "Panel de Control off again: restored")


@per_device
def retries_once_per_trigger_and_stop_after_three_refusals(dev):
    lo, hi, step, prof = DEVICES[dev]
    e, con, clock, path = engine(dev)
    e.prepare(A, offer=OFFER)
    session_1(e, con, clock)
    e.prepare(A, offer=OFFER, ctx=CTX)
    session_2(e, con, clock)
    con.apply = False
    b = prof - step
    for i in range(3):
        n = len(con.sent)
        e.launch(A, CTX, f"launch:r{i}")
        con.running = True
        for k in range(6):  # several ticks in one launch: one attempt
            clock.t += 30
            e.tick(A, 40 + 30 * k, True)
            q = e.get(A)["restore"].get("request") or {}
            if not q.get("answered") and con.sent and con.sent[-1]["req"] == q.get("req"):
                e.answer(A, {"tid": con.sent[-1]["tid"], "req": q["req"], "failed": True})
        con.running = False
        e.close(A, None)
        eq(len(con.sent) - n, 1, f"one attempt in launch {i}")
        eq((e.get(A)["state"], e.get(A)["restore"]["refused"], con.prof), ("restore_failed", i + 1, b))
    n = len(con.sent)
    relaunch(e, con, clock, "launch:r4")
    r = e.get(A)
    eq((len(con.sent), r["restore"].get("auto_stopped"), r["state"]), (n, True, "restore_failed"), "stopped")
    con.apply = True
    con.running = True
    e.launch(A, CTX, "launch:r5")
    e.tick(A, 40, True)
    e.retry(A)  # the manual retry remains
    steam_answer(e, con)
    clock.t += 30
    e.tick(A, 70, True)
    eq((e.get(A)["state"], con.prof), ("done", prof))


@per_device
def manual_way_out(dev):
    lo, hi, step, prof = DEVICES[dev]
    e, con, clock, path = engine(dev)
    e.prepare(A, offer=OFFER)
    session_1(e, con, clock)
    e.prepare(A, offer=OFFER, ctx=CTX)
    session_2(e, con, clock)
    eq(e.keep(A)["ok"], True)
    r = e.get(A)
    eq((r["state"], r["restore"]["result"]), ("done", "kept"))


@per_device
def session_1_lasts_seven_days_and_only_while_compatible(dev):
    lo, hi, step, prof = DEVICES[dev]
    e, con, clock, path = engine(dev)
    e.prepare(A, offer=OFFER)
    session_1(e, con, clock)
    clock.t += 6 * 86400
    eq(e.prepare(A, offer=OFFER, ctx=CTX)["ok"], True, "6 days")
    clock.t += 86400 + 1
    eq(e.get(A)["state"], "expired", "past 7 days, before playing session 2")
    eq(con.sent, [])
    for k, v in (("build", "101"), ("goal", "calidad"), ("target", 30),
                 ("fps_limit", {"value": 30, "source": "confirmed"}), ("source", "helper")):
        e, con, clock, path = engine(dev)
        e.prepare(A, offer=OFFER)
        session_1(e, con, clock)
        r = e.prepare(A, offer=OFFER, ctx={**CTX, k: v})
        eq((r["ok"], r["why"]), (False, f"changed:{k}"))
        e.prepare(A, offer=OFFER, ctx=CTX)
        e.launch(A, {**CTX, k: v}, "launch:2")  # changed after arming: found at launch
        eq((e.get(A)["state"], e.get(A)["why"], con.sent), ("expired", f"changed:{k}", []))


@per_device
def second_limit_choices(dev):
    lo, hi, step, prof = DEVICES[dev]
    e, con, clock, path = engine(dev)
    eq(e.prepare(A, offer=OFFER, limit_b=hi + 1)["why"], "limit_b", "out of the device's range")
    e.prepare(A, offer=OFFER, limit_b=lo)
    session_1(e, con, clock)
    eq(e.get(A)["limit_b"], lo, "the player's choice")
    eq(e.set_limit(A, prof)["why"], "limit_b", "never the first limit or above")
    eq(e.set_limit(A, prof + step)["why"], "limit_b")
    eq(e.set_limit(A, lo - 1)["why"], "limit_b")
    eq(e.set_limit(A, prof - 2 * step)["ok"], True)
    eq(e.get(A)["limit_b"], prof - 2 * step)
    # the player's limit already at the bottom: no lower step, session 2 can't be prepared
    e, con, clock, path = engine(dev)
    con.prof = lo
    e.prepare(A, offer=OFFER)
    session_1(e, con, clock)
    r = e.prepare(A, offer=OFFER, ctx=CTX)
    eq((r["ok"], r["why"], e.get(A)["state"]), (False, "limit_b", "ready_2"))


@per_device
def opaque_graphics_need_the_players_word(dev):
    e, con, clock, path = engine(dev)
    op = {**OFFER, "graphics": "opaque"}
    eq(e.prepare(A, offer=op)["why"], "confirm")
    r = e.prepare(A, offer=op, confirmed=True, scene="Bridge")
    eq((r["ok"], r["trial"]["graphics"], r["trial"]["confirmed"], T.view(r["trial"])["confidence"]),
       (True, "opaque", True, "low"))
    eq(e.prepare(A + 7, offer={"ok": False, "why": "no_telemetry"})["why"], "no_telemetry")


@per_device
def session_1_invalid_is_prepared_again(dev):
    e, con, clock, path = engine(dev)
    e.prepare(A, offer=OFFER)
    session_1(e, con, clock, ok=False)
    eq((e.get(A)["state"], e.get(A)["why"]), ("ready_1", "coverage"))
    e.launch(A, CTX, "launch:x")  # opened without preparing: an ordinary session
    eq(e.session(A), None, "no trial session")
    e.close(A, None)
    eq(e.get(A)["state"], "ready_1")
    e.prepare(A, offer=OFFER)
    eq(e.get(A)["state"], "armed_1")


@per_device
def another_game_cuts_the_session(dev):
    lo, hi, step, prof = DEVICES[dev]
    e, con, clock, path = engine(dev)
    e.prepare(A, offer=OFFER)
    session_1(e, con, clock)
    e.prepare(A, offer=OFFER, ctx=CTX)
    e.launch(A, CTX, "launch:2")
    con.running = True
    e.tick(A, 40, True)
    steam_answer(e, con)
    e.tick(A, 70, True)
    e.launch(OTHER, None, "launch:o")
    con.alone = False
    e.tick(A, 400, False)
    con.running = False
    e.close(OTHER, None)
    e.close(A, {"ok": True, "limit": prof - step, "win_min": 12})
    r = e.get(A)
    eq((r["state"], r["session_b"]["ok"], r["session_b"]["why"]), ("restore_on_launch", False, "other_game"))
    con.alone = True
    relaunch(e, con, clock, "launch:3")
    eq((e.get(A)["state"], con.prof), ("ready_2", prof))


@per_device
def manual_variant_never_writes(dev):
    lo, hi, step, prof = DEVICES[dev]
    e, con, clock, path = engine(dev, owner="panel")
    man = {**OFFER, "owner": "panel", "mode": "manual"}
    e.prepare(A, offer=man)
    session_1(e, con, clock, ctx={**CTX, "source": "panel"})
    e.prepare(A, offer=man, ctx={**CTX, "source": "panel"})
    con.prof = prof - 3  # the player lowers it in Panel de Control
    e.launch(A, {**CTX, "source": "panel"}, "launch:2")
    play(e, con, 30, 40)
    con.running = False
    e.close(A, {"ok": True, "limit": prof - 3, "win_min": 12, "result": {"comparable": True}})
    r = e.get(A)
    eq((r["state"], con.sent, T.view(r)["remind"]), ("done", [], True))


@per_device
def manual_variant_cancelled_never_writes(dev):
    """Codex review of #77, 1: cancelling a manual session 2 mid-game writes nothing, keeps the player's limit and
    reminds them to put theirs back, with the trial's own controller."""
    lo, hi, step, prof = DEVICES[dev]
    for owner in ("panel", "steam"):
        e, con, clock, path = engine(dev, owner=owner)
        man = {**OFFER, "owner": owner, "mode": "manual"}
        e.prepare(A, offer=man)
        session_1(e, con, clock, ctx={**CTX, "source": owner})
        e.prepare(A, offer=man, ctx={**CTX, "source": owner})
        con.prof = prof - 1  # the player lowers it themselves
        e.launch(A, {**CTX, "source": owner}, "launch:2")
        play(e, con, 30, 40)
        eq(e.get(A)["state"], "active_2", owner)
        e.cancel(A, "cancel:m")
        con.running = False
        e.close(A, None)
        r = e.get(A)
        v = T.view(r)
        eq((r["state"], con.sent, con.prof, v["remind"], v["owner"]), ("cancelled", [], prof - 1, True, owner), owner)
    e, con, clock, path = engine(dev, owner="panel")
    e.prepare(A, offer={**OFFER, "owner": "panel", "mode": "manual"})
    e.cancel(A, "cancel:early")
    eq(T.view(e.get(A))["remind"], False, "cancelled before session 2: nothing to put back")


@per_device
def helper_answers_at_once(dev):
    lo, hi, step, prof = DEVICES[dev]
    e, con, clock, path = engine(dev, owner="helper")
    hof = {**OFFER, "owner": "helper"}
    e.prepare(A, offer=hof)
    session_1(e, con, clock, ctx={**CTX, "source": "helper"})
    e.prepare(A, offer=hof, ctx={**CTX, "source": "helper"})
    e.launch(A, {**CTX, "source": "helper"}, "launch:2")
    con.running = True
    e.tick(A, 40, True)
    e.tick(A, 70, True)
    eq((e.get(A)["state"], con.prof), ("active_2", prof - step))
    e.cancel(A, "cancel:h")
    e.tick(A, 100, True)
    eq((e.get(A)["state"], con.prof), ("cancelled", prof))


@per_device
def an_unreadable_record_is_never_overwritten(dev):
    e, con, clock, path = engine(dev)
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text("{not json")
    r = e.prepare(A, offer=OFFER)
    eq((r["ok"], r["why"], path.read_text()), (False, "store", "{not json"))


@per_device
def a_queued_write_is_never_taken_as_not_applied(dev):
    """Review of U2.2, 1: cancelled while the write still waits in the frontend; the original read then proves
    nothing. The restore replaces the queued write and only its confirmation settles it."""
    lo, hi, step, prof = DEVICES[dev]
    e, con, clock, path = engine(dev)
    e.prepare(A, offer=OFFER)
    session_1(e, con, clock)
    e.prepare(A, offer=OFFER, ctx=CTX)
    con.delay = True
    e.launch(A, CTX, "launch:2")
    con.running = True
    e.tick(A, 40, True)
    e.cancel(A, "cancel:q")
    eq((e.get(A)["state"], con.sent[-1].get("restore")), ("restore_pending", True), "not settled by the read")
    e.answer(A, con.deliver())  # the restore (it replaced the second limit's write) lands and is answered
    clock.t += 30
    e.tick(A, 70, True)
    eq((e.get(A)["state"], con.prof), ("cancelled", prof))
    # the same with the second limit landing before the restore: the next launch reads it and puts the original back
    e, con, clock, path = engine(dev)
    e.prepare(A, offer=OFFER)
    session_1(e, con, clock)
    e.prepare(A, offer=OFFER, ctx=CTX)
    con.delay = True
    e.launch(A, CTX, "launch:2")
    con.running = True
    e.tick(A, 40, True)
    late = con.deliver()  # it lands, its answer is lost; the backend restarts
    con.running = False
    e2 = T.Engine(path, con, warmup_s=240, now=clock)
    e2.start("start:r", set())
    eq(e2.answer(A, late), True, "a late answer to the write is noted, never confirms the session")
    con.delay = False
    relaunch(e2, con, clock, "launch:3")
    eq((e2.get(A)["state"], con.prof), ("ready_2", prof))


@per_device
def a_read_back_other_than_asked_is_still_ours(dev):
    """Review of U2.2, 2: Steam confirms but the system holds a rounded value: SweetSpot's own, put back."""
    lo, hi, step, prof = DEVICES[dev]
    e, con, clock, path = engine(dev)
    e.prepare(A, offer=OFFER)
    session_1(e, con, clock)
    e.prepare(A, offer=OFFER, ctx=CTX)
    con.skew = -1  # never the original by chance
    e.launch(A, CTX, "launch:2")
    con.running = True
    e.tick(A, 40, True)
    steam_answer(e, con)
    clock.t += T.CONFIRM_S
    e.tick(A, 110, True)
    if step > 1:  # 1 W from the request on a 2 W-step device, nothing else read: the system's rounding of ours
        eq(con.sent[-1].get("restore"), True, "restored, not kept as someone else's")
        steam_answer(e, con)
        clock.t += 30
        e.tick(A, 140, True)
        eq((e.get(A)["state"], e.get(A)["why"], con.prof), ("ready_2", "not_applied", prof))
    else:  # a whole step away on a 1 W-step device: no proof it is SweetSpot's, kept and told
        eq((e.get(A)["state"], e.get(A)["last_restore"]["result"], con.prof), ("ready_2", "changed", prof - step - 1))
        assert any(x.get("kind") == "kept" for x in con.events)


@per_device
def one_refusal_counts_once(dev):
    """Review of U2.2, 3: a confirmed restore that doesn't take is one refusal, however many ticks follow."""
    lo, hi, step, prof = DEVICES[dev]
    e, con, clock, path = engine(dev)
    e.prepare(A, offer=OFFER)
    session_1(e, con, clock)
    e.prepare(A, offer=OFFER, ctx=CTX)
    session_2(e, con, clock)
    con.apply = False
    e.launch(A, CTX, "launch:3")
    con.running = True
    e.tick(A, 40, True)
    steam_answer(e, con)
    for i in range(10):
        clock.t += 30
        e.tick(A, 70 + 30 * i, True)
    r = e.get(A)
    eq((r["state"], r["restore"]["refused"], len([m for m in con.sent if m.get("restore")])), ("restore_failed", 1, 1))


@per_device
def passing_states_at_launch_keep_session_1(dev):
    e, con, clock, path = engine(dev)
    e.prepare(A, offer=OFFER)
    session_1(e, con, clock)
    e.prepare(A, offer=OFFER, ctx=CTX)
    e.launch(A, {**CTX, "fps_limit": {"value": None, "source": "pending"}}, "launch:2")
    r = e.get(A)
    eq((r["state"], r["why"], r["session_a"]["sid"], con.sent), ("ready_2", "pending", "s1", []))
    e.close(A, None)
    eq(e.prepare(A, offer=OFFER, ctx=CTX)["ok"], True)


@per_device
def opaque_graphics_vouched_for_each_session(dev):
    e, con, clock, path = engine(dev)
    op = {**OFFER, "graphics": "opaque"}
    e.prepare(A, offer=op, confirmed=True)
    session_1(e, con, clock)
    eq(e.prepare(A, offer=op, ctx=CTX)["why"], "confirm")
    eq(e.prepare(A, offer=op, ctx=CTX, confirmed=True)["ok"], True)


def _to_confirmed(dev, **kw):
    """Codex review of ba6b72e: session 2's write confirmed by Steam, not read back yet."""
    lo, hi, step, prof = DEVICES[dev]
    e, con, clock, path = engine(dev, **kw)
    e.prepare(A, offer=OFFER)
    session_1(e, con, clock)
    e.prepare(A, offer=OFFER, ctx=CTX)
    e.launch(A, CTX, "launch:2")
    con.running = True
    e.tick(A, 40, True)
    steam_answer(e, con)
    return e, con, clock, path


@per_device
def codex_1_a_players_value_is_never_taken_for_ours(dev):
    lo, hi, step, prof = DEVICES[dev]
    e, con, clock, path = _to_confirmed(dev)
    con.prof = 10  # the player sets 10 W before the first independent read
    clock.t += T.CONFIRM_S + 1
    e.tick(A, 100, True)
    r = e.get(A)
    eq((con.prof, r["last_restore"]["result"], r["state"]), (10, "changed", "ready_2"), "kept")
    assert any(x.get("kind") == "kept" and x.get("value") == 10 for x in con.events), "and told"
    eq([m for m in con.sent if m.get("restore")], [], "nothing written over it")
    # the same through Steam's own notice of the player's change (steam_written → note_player)
    for v in sorted({prof - step - (1 if step > 1 else 0), prof - step}):  # near or at the request
        e, con, clock, path = _to_confirmed(dev)
        con.prof = v
        e.note_player(A, v)  # only Steam's notice tells it is the player's
        clock.t += T.CONFIRM_S + 1
        e.tick(A, 100, True)
        e.cancel(A, "cancel:p")
        e.tick(A, 130, True)
        r = e.get(A)
        eq((con.prof, (r.get("last_restore") or r["restore"]).get("result"),
            [m for m in con.sent if m.get("restore")]), (v, "changed", []), f"player at {v}")


@per_device
def codex_2_a_queued_restore_never_lands_after_a_change(dev):
    lo, hi, step, prof = DEVICES[dev]
    e, con, clock, path = _to_confirmed(dev)
    e.tick(A, 60, True)
    con.delay = True
    e.cancel(A, "cancel:1")
    con.prof = 10
    e.tick(A, 80, True)
    eq((e.get(A)["state"], con.prof), ("cancelled", 10))
    eq(con.deliver(), None, "dropped, and refused if it were still queued")
    eq(con.prof, 10)
    # still queued when the player changes it (the drop lost): the check right before writing refuses it
    e, con, clock, path = _to_confirmed(dev)
    e.tick(A, 60, True)
    con.delay = True
    e.cancel(A, "cancel:1")
    q = con.queued
    con.prof = 10
    con.queued = q
    eq((con.deliver(), con.prof), (None, 10))
    # keep (the manual way out) with a restore queued
    e, con, clock, path = _to_confirmed(dev)
    e.tick(A, 60, True)
    con.delay = True
    e.cancel(A, "cancel:1")
    q = con.queued
    e.keep(A)
    con.queued = q
    eq((con.deliver(), con.prof), (None, prof - step), "kept as the player chose")
    # an old or repeated order: only the standing request number is written
    e, con, clock, path = _to_confirmed(dev)
    e.tick(A, 60, True)
    con.delay = True
    e.cancel(A, "cancel:1")
    q = dict(con.queued)
    eq(e.check(A, {**q, "req": q["req"] + 1}), False, "another number")
    eq(e.check(A, {**q, "watts": q["watts"] - 1}), False, "another value")
    eq(e.check(OTHER, q), False, "another game")
    eq(e.check(A, q), True, "the standing one")
    e.answer(A, con.deliver())
    eq(e.check(A, q), False, "already answered")


@per_device
def codex_3_never_restored_through_another_controller(dev):
    lo, hi, step, prof = DEVICES[dev]
    e, con, clock, path = _to_confirmed(dev)
    e.tick(A, 60, True)
    n = len(con.sent)
    con.owner_ = "helper"
    e.cancel(A, "cancel:1")
    r = e.get(A)
    eq((r["state"], r["restore"]["why"], len(con.sent)), ("restore_pending", "owner", n), "waits, writes nothing")
    assert any(x.get("kind") == "restore_owner" for x in con.events)
    con.owner_ = "steam"
    e.tick(A, 90, True)
    steam_answer(e, con)
    clock.t += 30
    e.tick(A, 120, True)
    eq((e.get(A)["state"], con.prof), ("cancelled", prof), "Steam again: restored through Steam")
    # the reverse: written by the helper, Steam owns the power now
    e, con, clock, path = engine(dev, owner="helper")
    hof = {**OFFER, "owner": "helper"}
    e.prepare(A, offer=hof)
    session_1(e, con, clock, ctx={**CTX, "source": "helper"})
    e.prepare(A, offer=hof, ctx={**CTX, "source": "helper"})
    e.launch(A, {**CTX, "source": "helper"}, "launch:2")
    con.running = True
    e.tick(A, 40, True)
    e.tick(A, 70, True)
    n = len(con.sent)
    con.owner_ = "steam"
    e.cancel(A, "cancel:2")
    eq((e.get(A)["restore"]["why"], len(con.sent)), ("owner", n))
    # changed between the read and the write (helper): voided, nothing written
    e, con, clock, path = engine(dev, owner="helper")
    e.prepare(A, offer=hof)
    session_1(e, con, clock, ctx={**CTX, "source": "helper"})
    e.prepare(A, offer=hof, ctx={**CTX, "source": "helper"})
    e.launch(A, {**CTX, "source": "helper"}, "launch:2")
    con.running = True
    send = con.send

    def racy(appid, msg):  # the player moves it right after SweetSpot's read
        con.prof = 10
        return send(appid, msg)
    con.send = racy
    e.tick(A, 40, True)
    eq((con.prof, e.get(A)["power"]["request"].get("voided") is not None), (10, True))


@per_device
def codex_3a63d11_2_the_player_back_at_b_keeps_it(dev):
    """Review of 3a63d11, 2: the second limit confirmed, cancelled, the restore queued; the player sets 10 W then
    goes back to the second limit. The queued restore no longer stands in the engine itself (no drop needed), and
    a retry never writes over the player's choice."""
    lo, hi, step, prof = DEVICES[dev]
    e, con, clock, path = _to_confirmed(dev)
    e.tick(A, 60, True)
    con.delay = True
    e.cancel(A, "cancel:1")
    q = dict(con.queued)
    con.prof = 10
    e.note_player(A, 10)
    con.prof = prof - step
    e.note_player(A, con.prof)  # back at the second limit: the player's own choice now
    eq(e.check(A, q), False, "the stale restore no longer stands")
    con.queued = q  # the drop got lost: the writer still has it
    eq((con.deliver(), con.prof), (None, prof - step))
    for trig in ("launch:x", None):
        if trig:
            e.close(A, None)
            relaunch(e, con, clock, trig)
        else:
            e.retry(A) if e.get(A)["state"] in T.RESTORE else None
        eq(con.prof, prof - step, f"{trig or 'manual retry'}: the player's value")
    r = e.get(A)
    eq((r["state"], (r.get("last_restore") or r["restore"]).get("result")), ("cancelled", "changed"))
    eq([m for m in con.sent if m.get("restore") and m is not q and m["req"] != q["req"]], [], "no other restore sent")


def _cut_flow(dev, owner):
    """A whole trial, keeping every saved record with the console at that moment."""
    lo, hi, step, prof = DEVICES[dev]
    e, con, clock, path = engine(dev, owner=owner)
    off = {**OFFER, "owner": owner}
    ctx = {**CTX, "source": owner}
    e.prepare(A, offer=off)
    session_1(e, con, clock, ctx=ctx)
    e.prepare(A, offer=off, ctx=ctx)
    e.launch(A, ctx, "launch:2")
    con.running = True
    e.tick(A, 40, True)
    if owner == "steam":
        steam_answer(e, con)
    for i in range(2, 45):
        clock.t += 30
        e.tick(A, 30 * i, True)
    e.cancel(A, "cancel:z")  # cancelled while playing: restored now
    if owner == "steam":
        steam_answer(e, con)
    clock.t += 30
    e.tick(A, 1400, True)
    con.running = False
    e.close(A, None)
    eq((e.get(A)["state"], con.prof), ("cancelled", prof), "the flow itself")
    return con.snaps, prof, prof - step


def _recover_from(dev, owner, text, value, prof, b):
    """A restart from a saved record, the console holding `value`: start, then the game's next launches."""
    lo, hi, step, _ = DEVICES[dev]
    path = Path(tempfile.mkdtemp(prefix="sweetspot-cut-")) / "trials.json"
    path.write_text(text)
    con = Console(lo, hi, step, value, owner)
    clock = Clock()
    e = T.Engine(path, con, warmup_s=240, now=clock)
    e.start("start:1", set())
    for i in range(3):
        relaunch(e, con, clock, f"launch:c{i}")
    return e, con


@test
def every_saved_transition_survives_a_cut():
    """Cut (restart or power-off) after every save, with the write sent or not: the original comes back, or
    nothing was written; never left at the second limit; recovering again writes nothing."""
    for dev in DEVICES:
        for owner in ("steam", "helper"):
            DEVICES_PROF[0] = DEVICES[dev][3]
            snaps, prof, b = _cut_flow(dev, owner)
            assert len(snaps) >= 8, len(snaps)
            for i, (text, value) in enumerate(snaps):
                rec = json.loads(text)[str(A)]
                for v in sorted({value, prof, b} if rec["state"] in T.WRITTEN else {value}):
                    tag = f"[{dev}/{owner}] cut {i} at {rec['state']} with {v} W"
                    e, con = _recover_from(dev, owner, text, v, prof, b)
                    r = e.get(A)
                    eq(con.prof, prof, tag + ": the original limit")
                    assert r["state"] not in ("applying", "active_1", "active_2") + T.RESTORE, (tag, r["state"])
                    n = len(con.sent)
                    e.start("start:2", set())
                    relaunch(e, con, Clock(), "launch:again")
                    eq((len(con.sent), con.prof), (n, prof), tag + ": idempotent")


SHORTCUT = 3200000501  # a non-Steam shortcut: Steam keeps its id when it is told to open another game


def _with_id(f):
    """Run with the tests' game being that shortcut."""
    def run():
        global A
        was, A, Console.who = A, SHORTCUT, "alfa"
        try:
            f()
        finally:
            A, Console.who = was, None
    run.__name__ = f.__name__
    return test(run)


def _everything(e, con, clock, ctx):
    """All that can be asked of the engine for an app id, by the player, the watcher, Steam's answers and a reload."""
    last = dict(con.sent[-1]) if con.sent else {"tid": "x", "req": 1, "watts": 5}
    e.start("start:other", set())
    con.running = True
    e.start("start:playing", {A})
    e.launch(A, ctx, "launch:other")
    for i in range(12):
        clock.t += 30
        e.tick(A, 40 + 30 * i, True)
    for tid in {last["tid"], *(r["id"] for r in e.store.load().values() if isinstance(r, dict) and r.get("id"))}:
        eq(e.check(A, {**last, "tid": tid}), False, "a queued write is never let through")
    e.retry(A), e.cancel(A, "cancel:other"), e.keep(A), e.set_limit(A, con.lo), e.note_player(A, con.lo)
    e.close(A, {"ok": True, "limit": con.prof, "at": "dx", "sid": "sx", "win_min": 15, "ctx": ctx})
    con.running = False


@_with_id
def a_trial_never_acts_on_another_game():
    """From every record a trial leaves, with the limit written or not: the shortcut opens another game now, or it can't
    be told which. Nothing is read, sent or let through, and the other game sees no trial. Once its own game is back,
    its limit comes back, once."""
    for dev in DEVICES:
        for owner in ("steam", "helper"):
            DEVICES_PROF[0], Console.who = DEVICES[dev][3], "alfa"
            ctx = {**CTX, "source": owner}
            snaps, prof, b = _cut_flow(dev, owner)
            for i, (text, value) in enumerate(snaps):
                rec = next(iter(json.loads(text).values()))
                for v in sorted({value, prof, b} if rec["state"] in T.WRITTEN else {value}):
                    for who in ("bravo", None):
                        tag = f"[{dev}/{owner}] {who}, cut {i} at {rec['state']} with {v} W"
                        path = Path(tempfile.mkdtemp(prefix="sweetspot-other-")) / "trials.json"
                        path.write_text(text)
                        con, clock = Console(*DEVICES[dev][:3], v, owner), Clock()
                        con.who = who
                        e = T.Engine(path, con, warmup_s=240, now=clock)
                        try:
                            _everything(e, con, clock, ctx)
                        except AssertionError as ex:
                            raise AssertionError(f"{tag}: {ex}") from None
                        eq((con.sent, con.prof, e.get(A), con.events), ([], v, None, []), tag)
                        con.who = "alfa"
                        for n in range(3):
                            relaunch(e, con, clock, f"launch:back{n}")
                        if rec["state"] in T.WRITTEN:
                            eq(con.prof, prof, tag + ": its own limit, with its own game")
                        n = len(con.sent)
                        relaunch(e, con, clock, "launch:again")
                        eq(len(con.sent), n, tag + ": once")


@_with_id
def the_game_changes_in_the_middle_of_a_session():
    """At each moment of session 2: before the write, with it queued, confirmed, while measuring, while restoring."""
    for dev in DEVICES:
        prof = DEVICES[dev][3]
        DEVICES_PROF[0] = prof
        for owner in ("steam", "helper"):
            for moment in ("armed", "queued", "confirmed", "measuring", "restoring"):
                Console.who = "alfa"
                off, ctx = {**OFFER, "owner": owner}, {**CTX, "source": owner}
                e, con, clock, path = engine(dev, owner=owner)
                e.prepare(A, offer=off), session_1(e, con, clock, ctx=ctx), e.prepare(A, offer=off, ctx=ctx)
                con.delay = owner == "steam" and moment == "queued"
                e.launch(A, ctx, "launch:2")
                con.running = True
                if moment != "armed":
                    e.tick(A, 40, True)
                if moment not in ("armed", "queued") and owner == "steam":
                    steam_answer(e, con)
                if moment in ("measuring", "restoring"):
                    for i in range(2, 20):
                        clock.t += 30
                        e.tick(A, 30 * i, True)
                if moment == "restoring":
                    con.delay = owner == "steam"
                    e.cancel(A, "cancel:q")
                con.who, held, sent = "bravo", con.prof, len(con.sent)
                tag = (dev, owner, moment)
                eq(con.deliver(), None, (tag, "what was queued in Steam's writer is refused"))
                for i in range(20, 24):
                    clock.t += 30
                    e.tick(A, 30 * i, True)
                con.running = False
                e.close(A, {"ok": True, "limit": held, "at": "d2", "sid": "s2", "win_min": 12, "result": {"comparable": True}})
                eq((con.prof, len(con.sent), e.get(A)), (held, sent, None), tag)
                con.who, con.delay = "alfa", False
                r = e.get(A)
                assert r["state"] not in ("active_1", "active_2", "applying") and not (r.get("session_b") or {}).get("ok"), (tag, r["state"])
                for n in range(3):
                    relaunch(e, con, clock, f"launch:b{n}")
                    if con.sent and owner == "steam" and e.get(A)["state"] in T.RESTORE:
                        steam_answer(e, con)
                eq(con.prof, prof, (tag, "its limit is back with it"))


@_with_id
def each_guard_on_its_own():
    """The last check before a write, recovery at a reload, notices, and the session of the other game."""
    for dev in DEVICES:
        for owner in ("steam", "helper"):
            prof = DEVICES_PROF[0] = DEVICES[dev][3]
            off, ctx = {**OFFER, "owner": owner}, {**CTX, "source": owner}

            def to_session_2():
                Console.who = "alfa"
                e, con, clock, path = engine(dev, owner=owner)
                e.prepare(A, offer=off), session_1(e, con, clock, ctx=ctx), e.prepare(A, offer=off, ctx=ctx), e.launch(A, ctx, "launch:2")
                con.running = True
                return e, con, clock, path
            # it changes between the original being read and the write leaving
            e, con, clock, path = to_session_2()
            read = con.read

            def late(appid):
                v = read(appid)
                con.who = "bravo"
                return v
            con.read = late
            e.tick(A, 40, True)
            eq((con.sent, con.prof), ([], prof), (dev, owner, "between the read and the write"))
            # a reload with the other game open and its limit readable: Alfa's restoration isn't decided from it
            e, con, clock, path = to_session_2()
            e.tick(A, 40, True)
            steam_answer(e, con) if owner == "steam" else None
            for held in (prof, prof - DEVICES[dev][2], DEVICES[dev][0]):
                p2 = Path(tempfile.mkdtemp(prefix="sweetspot-guard-")) / "trials.json"
                p2.write_text(path.read_text())
                c2 = Console(*DEVICES[dev][:3], held, owner)
                c2.who, c2.running = "bravo", True
                e2 = T.Engine(p2, c2, warmup_s=240, now=clock)
                e2.start("start:r", set())
                rec = next(iter(json.loads(p2.read_text()).values()))
                eq((c2.sent, c2.prof, c2.events, rec["state"], rec["restore"].get("result")), ([], held, [], "restore_pending", None), (dev, owner, held))
        # Alfa's restore refused late, with Bravo's own trial running: noted in Alfa's, and Bravo's session goes on
        Console.who = "alfa"
        e, con, clock, path = engine(dev)
        e.prepare(A, offer=OFFER), session_1(e, con, clock), e.prepare(A, offer=OFFER, ctx=CTX), e.launch(A, CTX, "launch:2")
        con.running = True
        e.tick(A, 40, True), steam_answer(e, con), e.cancel(A, "cancel:n")
        q = dict(con.sent[-1])
        assert q.get("restore")
        con.running = False
        e.close(A, None)
        con.who = "bravo"
        e.prepare(A, offer=OFFER), e.launch(A, CTX, "launch:b")
        con.running, con.events = True, []
        eq(e.answer(A, {"tid": q["tid"], "req": q["req"], "failed": True}), True)
        eq((con.events, e.session(A)["cut"], e.get(A)["state"]), ([], None, "active_1"), "Bravo isn't told, nor cut")
        con.who = "alfa"
        eq(e.get(A)["restore"]["refused"], 1)
        # and a write of Alfa's voided then
        e, con, clock, path = engine(dev)
        con.who, con.delay = "alfa", True
        e.prepare(A, offer=OFFER), session_1(e, con, clock), e.prepare(A, offer=OFFER, ctx=CTX), e.launch(A, CTX, "launch:2")
        con.running = True
        e.tick(A, 40, True)
        w = dict(con.sent[-1])
        e.rt.pop(A)
        con.who = "bravo"
        e.prepare(A, offer=OFFER), e.launch(A, CTX, "launch:b")
        eq(e.check(A, w), False)
        eq((e.session(A)["cut"], e.get(A)["state"]), (None, "active_1"), "Bravo's session isn't cut")


@_with_id
def each_game_of_a_shortcut_has_its_own_trial():
    for dev in DEVICES:
        DEVICES_PROF[0], Console.who = DEVICES[dev][3], "alfa"
        e, con, clock, path = engine(dev)
        e.prepare(A, offer=OFFER, scene="Alfa"), session_1(e, con, clock)
        eq(e.get(A)["state"], "ready_2")
        con.who = "bravo"
        eq(e.get(A), None, "Alfa's session 1 isn't Bravo's")
        r = e.prepare(A, offer=OFFER, ctx=CTX, scene="Bravo")
        eq((r["ok"], r["trial"]["state"], r["trial"]["scene"], r["trial"]["session_a"]), (True, "armed_1", "Bravo", None), "it starts with its own session 1")
        con.who = None
        eq(e.prepare(A, offer=OFFER)["why"], "identity", "not known: none is prepared")
        con.who = "alfa"
        eq((e.get(A)["state"], e.get(A)["scene"]), ("ready_2", "Alfa"), "kept, and not written over")
        eq(T.Engine(path, con, warmup_s=240, now=clock).get(A)["scene"], "Alfa", "also after a reload")
        assert "alfa" not in json.dumps(T.view(e.get(A))).lower().replace('"scene": "alfa"', ""), "the panel isn't told how it's identified"


@test
def a_damaged_record_never_stops_the_others():
    """Whatever is wrong with one entry: another game's trial is read, survives a start and gets its limit back; the
    entry stays as it was, and nothing is done for it."""
    G = 3100004567
    base = {"id": "b", "appid": G, "state": "armed_1", "who": "x", "mode": "auto", "owner": "steam"}
    assert T.Engine._sound(f"{G}@x", base), "(what's wrong below is only what each one changes)"
    full = {**base, "state": "restore_pending", "launches": 1, "restore": {"refused": 0},
            "power": {"original": {"value": 20, "owner": "steam"}, "request": {"value": 15, "req": 5}, "confirmed_at": 1}}
    bad = [{**base, "who": w} for w in (123, ["x"], {"a": 1}, True, None, "", "steam:5", f"steam:{G}", "y")] \
        + [{**base, "appid": x} for x in (str(G), float(G), None, [G], True, -1, 0, 2**32, G + 1)] \
        + [{**base, "id": x} for x in (None, 5, ["b"], "")] + [{**base, "state": x} for x in (None, 5, ["armed_1"], {}, "other")] \
        + [{**full, k: v} for k, v in (("power", "x"), ("power", [1]), ("power", {"original": 20}), ("power", {"original": {"value": "20"}, "request": {"value": 15, "req": 5}}),
                                       ("power", {"original": {"value": 20}, "request": {"value": 15}}), ("restore", 3), ("restore", {"refused": "many"}), ("restore", {"request": "r"}),
                                       ("expires", "soon"), ("launches", [1]), ("log", {}), ("next", "nowhere"), ("session_a", "a"), ("session_b", 7), ("limit_b", "low"), ("mode", 4), ("mode", None), ("owner", None), ("owner", 3),
                                       ("power", {**full["power"], "original": {"value": 20, "appid": 440}}), ("power", {**full["power"], "request": {"value": 15, "req": 5, "tid": "other"}}),
                                       ("power", {**full["power"], "request": {"value": 15, "req": 5, "appid": 440}}))] \
        + [{**base, "state": "applying"}, {**base, "state": "applying", "power": {}}, "text", 7, None, [], {}]
    for dev in DEVICES:
        prof = DEVICES_PROF[0] = DEVICES[dev][3]
        e, con, clock, path = engine(dev)
        e.prepare(A, offer=OFFER), session_1(e, con, clock), e.prepare(A, offer=OFFER, ctx=CTX), e.launch(A, CTX, "launch:2")
        con.running = True
        e.tick(A, 40, True), steam_answer(e, con)
        own = path.read_text()
        for x in bad:
            p2 = Path(tempfile.mkdtemp(prefix="sweetspot-bad-")) / "trials.json"
            p2.write_text(json.dumps({f"{G}@x": x, **json.loads(own)}))  # (read before the good one)
            c2, clock2 = Console(*DEVICES[dev][:3], prof - DEVICES[dev][2]), Clock()
            c2.who = "x"
            e2 = T.Engine(p2, c2, warmup_s=240, now=clock2)
            eq(e2.get(A)["state"], "applying", x)
            e2.start("start:1", set())
            for g in (G,):
                c2.running = True
                eq((e2.get(g), e2.launch(g, CTX, "l"), e2.tick(g, 60, True), e2.check(g, {"tid": "b", "req": 5, "watts": 15}), e2.answer(g, {"tid": "b", "req": 5, "watts": 15}),
                    e2.retry(g)["ok"], e2.cancel(g, "c")["ok"], e2.keep(g)["ok"], e2.close(g, None), c2.sent), (None, None, [], False, False, False, False, False, None, []), x)
                eq(e2.prepare(g, offer=OFFER), {"ok": False, "why": "store"}, "never written over")
                c2.running = False
            relaunch(e2, c2, clock2, "launch:r")
            eq((c2.prof, e2.get(A)["restore"].get("result") or e2.get(A)["last_restore"]["result"], json.loads(p2.read_text())[f"{G}@x"]), (prof, "restored", x), x)
        # the same with a Steam game's own entry damaged: the others go on, and it's never written over
        p3 = Path(tempfile.mkdtemp(prefix="sweetspot-bad-")) / "trials.json"
        hurt = {**json.loads(own)[str(A)], "power": "lost"}
        p3.write_text(json.dumps({str(A): hurt}))
        c3 = Console(*DEVICES[dev][:3], prof)
        e3 = T.Engine(p3, c3, warmup_s=240, now=Clock())
        e3.start("start:1", set())
        eq((e3.get(A), e3.prepare(A, offer=OFFER)["why"], e3.prepare(OTHER, offer=OFFER)["ok"], json.loads(p3.read_text())[str(A)]), (None, "store", True, hurt))
        # one that can't be settled for another reason (its write fails) doesn't stop the next one
        p4 = Path(tempfile.mkdtemp(prefix="sweetspot-bad-")) / "trials.json"
        rec = json.loads(own)[str(A)]
        p4.write_text(json.dumps({str(OTHER): json.loads(json.dumps(rec).replace(str(A), str(OTHER)).replace(rec["id"], "o")), str(A): rec}))
        e4 = T.Engine(p4, Console(*DEVICES[dev][:3], prof), warmup_s=240, now=Clock())
        real = e4._set

        def fails(r, *args):
            if r["appid"] == OTHER:
                raise OSError("no space")
            real(r, *args)
        e4._set = fails
        try:
            e4.start("start:1", set())
            raise AssertionError("it wasn't said")
        except OSError:
            pass
        eq(json.loads(p4.read_text())[str(A)]["state"], "restore_on_launch", "the other one was settled")
        # a part lost as null, with the limit written: it still comes back. Values no trial leaves are never sent
        text, b = own, prof - DEVICES[dev][2]
        for change, sent in ((("restore", None), True), (("log", None), True), (("next", None), True), (("value", -5), False), (("value", 0), False), (("value", b), False),
                             (("value", prof + 0.5), False), (("value", 10**9), False)):
            r = json.loads(text)[str(A)]
            r.update({change[0]: change[1]} if change[0] != "value" else {"power": {**r["power"], "original": {**r["power"]["original"], "value": change[1]}}})
            p5 = Path(tempfile.mkdtemp(prefix="sweetspot-bad-")) / "trials.json"
            p5.write_text(json.dumps({str(A): r}))
            c5, clock5 = Console(*DEVICES[dev][:3], b), Clock()
            e5 = T.Engine(p5, c5, warmup_s=240, now=clock5)
            e5.start("start:1", set())
            relaunch(e5, c5, clock5, "launch:n")
            eq((c5.prof, bool(c5.sent)), (prof if sent else b, sent), (dev, change))
            if not sent:
                eq((e5.get(A)["state"], [x["kind"] for x in c5.events].count("restore_failed")), ("restore_failed", 1), (dev, change, "said once"))
                eq((e5.retry(A)["ok"], c5.sent, e5.keep(A)["ok"]), (True, [], True), "and the player can end it")
    # everything the engine itself writes is sound
    for dev in DEVICES:
        for owner in ("steam", "helper"):
            DEVICES_PROF[0] = DEVICES[dev][3]
            for text, _ in _cut_flow(dev, owner)[0]:
                for k, v in json.loads(text).items():
                    assert T.Engine._sound(k, v), v


@test
def nothing_outside_what_the_console_takes_is_ever_written():
    """Before a trial, when it's written, when a queued write lands and when the original is put back; at the exact limit it
    is, just over it isn't. It's never brought into range either: what's known stays, the player is told, and it's put back
    if the console takes it again."""
    for dev in DEVICES:
        lo, hi, step, prof = DEVICES[dev]
        DEVICES_PROF[0] = prof
        for owner in ("steam", "helper"):
            off, ctx = {**OFFER, "owner": owner}, {**CTX, "source": owner}

            def go(limit, session=True):
                e, con, clock, path = engine(dev, owner=owner)
                con.prof = limit
                e.prepare(A, offer=off), session_1(e, con, clock, ctx=ctx)
                return e, con, clock, path
            # the player's own limit, at the range's end and past it
            for limit, ok in ((hi, True), (hi + 1, False), (2 * hi, False), (lo + step, True)):
                e, con, clock, path = go(limit)
                r = e.prepare(A, offer=off, ctx=ctx)
                eq((r["ok"], r.get("why")), (ok, None if ok else "range"), (dev, owner, limit))
                e.launch(A, ctx, "launch:2")
                con.running = True
                e.tick(A, 40, True)
                eq((len(con.sent), con.prof), (1, limit - step) if ok else (0, limit), (dev, owner, limit))
            # it changes between being prepared and the game loading
            for limit in (hi + 1, 2 * hi):
                e, con, clock, path = go(prof)
                e.prepare(A, offer=off, ctx=ctx)
                con.prof = limit
                e.launch(A, ctx, "launch:2")
                con.running = True
                e.tick(A, 40, True)
                eq((con.sent, con.prof, e.get(A)["state"], e.get(A)["why"]), ([], limit, "ready_2", "range"), (dev, owner, limit))
            # what the console takes shrinks (unplugged): while queued, and once written
            for moment in ("queued", "written", "restore queued"):
                if owner == "helper" and moment != "written":
                    continue  # (it answers at once: nothing waits)
                e, con, clock, path = go(prof)
                e.prepare(A, offer=off, ctx=ctx)
                con.delay = moment == "queued"
                e.launch(A, ctx, "launch:2")
                con.running = True
                e.tick(A, 40, True)
                if moment == "queued":
                    con.hi = prof - step  # it would take the second limit, but not the original afterwards
                    eq((con.deliver(), con.prof), (None, prof), (dev, moment))
                    continue
                steam_answer(e, con) if owner == "steam" else None
                clock.t += 30
                e.tick(A, 70, True)
                if moment == "restore queued":
                    con.delay = True
                    e.cancel(A, "cancel:r")
                    con.hi = prof - 1
                    eq((con.deliver(), con.prof), (None, prof - step), (dev, moment))
                    n = len(con.sent)
                else:
                    n, con.hi = len(con.sent), prof - 1
                    e.cancel(A, "cancel:r")
                con.delay = False
                con.running = False
                e.close(A, None)
                relaunch(e, con, clock, "launch:3")
                r = e.get(A)
                eq((len(con.sent), con.prof, r["state"], r["restore"]["why"], r["power"]["original"]["value"]), (n, prof - step, "restore_failed", "range", prof), (dev, owner, moment))
                eq([x["kind"] for x in con.events].count("restore_failed"), 1, "said once, though it's looked at every few seconds")
                for i in range(6):  # nor when its reading comes and goes
                    con.readable, clock.t = i % 2 == 0, clock.t + 5
                    e.tick(A, 200 + i, True)
                con.readable = True
                eq([x["kind"] for x in con.events].count("restore_failed"), 1)
                eq(T.view(r)["restore"]["why"], "range", "the panel can say why")
                e.retry(A), e.start("start:9", set())
                eq((len(con.sent), con.prof), (n, prof - step), "nor by hand, nor at a reload")
                con.hi = prof  # exactly what it needs
                relaunch(e, con, clock, "launch:4")
                if owner == "steam" and e.get(A)["state"] in T.RESTORE:
                    steam_answer(e, con)
                    relaunch(e, con, clock, "launch:5")
                eq((con.prof, con.sent[-1]["watts"], e.get(A)["state"] in T.RESTORE), (prof, prof, False), (dev, owner, moment, "back once it can be"))
            # what it takes can't be read for a moment: nothing is written or decided, and it goes on by itself
            e, con, clock, path = go(prof)
            con.blind = True
            eq((e.prepare(A, offer=off, ctx=ctx)["why"], e.set_limit(A, lo)["why"]), ("context", "context"), (dev, owner))
            con.blind = False
            e.prepare(A, offer=off, ctx=ctx), e.launch(A, ctx, "launch:2")
            con.running = con.blind = True
            e.tick(A, 40, True)
            eq((con.sent, e.get(A)["state"]), ([], "armed_2"), (dev, owner))
            con.blind = False
            e.tick(A, 45, True)
            eq(len(con.sent), 1)
            steam_answer(e, con) if owner == "steam" else None
            con.blind, con.events = True, []
            e.cancel(A, "cancel:b"), e.tick(A, 80, True)
            eq((len(con.sent), con.prof, e.get(A)["state"], con.events), (1, prof - step, "restore_pending", []), (dev, owner))
            con.blind = False
            e.tick(A, 85, True)
            eq((len(con.sent), con.sent[-1]["watts"]), (2, prof), (dev, owner, "then it's sent"))
            if owner == "steam":  # queued, and it can't be read when it lands
                e, con, clock, path = go(prof)
                e.prepare(A, offer=off, ctx=ctx), e.launch(A, ctx, "launch:2")
                con.running = con.delay = True
                e.tick(A, 40, True)
                con.blind = True
                eq((con.deliver(), con.prof), (None, prof))
                # never answered, the original there all along and now out of range: settled as before, without a write
                e, con, clock, path = go(prof)
                e.prepare(A, offer=off, ctx=ctx), e.launch(A, ctx, "launch:2")
                con.running = con.delay = True
                e.tick(A, 40, True)
                con.hi, con.running, n = prof - 1, False, len(con.sent)
                e.close(A, None)
                for i in range(6):
                    relaunch(e, con, clock, f"launch:u{i}")
                eq((len(con.sent), con.prof, e.get(A)["state"] in T.RESTORE), (n, prof, False), (dev, "it was already back"))
            # in that same instant the original stops fitting, though the second limit still does (or it can't be read): not sent
            for left in (prof - 1, prof - step, None):
                e, con, clock, path = go(prof)
                e.prepare(A, offer=off, ctx=ctx), e.launch(A, ctx, "launch:2")
                con.running, save = True, e.store.save

                def less(data):
                    save(data)
                    con.hi, con.blind = left or con.hi, left is None
                e.store.save = less
                e.tick(A, 40, True)
                eq((con.sent, con.prof), ([], prof), (dev, owner, left))
                e.store.save, con.hi, con.blind = save, hi, False
                clock.t += 30
                e.tick(A, 75, True)
                assert e.get(A)["state"] not in ("applying", "active_2") and con.prof == prof, (dev, owner, left, "nothing to put back")
            # only the second limit no longer fits: that never keeps the original from going back
            for queued in (False, True):
                e, con, clock, path = go(prof)
                e.prepare(A, offer=off, ctx=ctx), e.launch(A, ctx, "launch:2")
                con.running = True
                e.tick(A, 40, True)
                steam_answer(e, con) if owner == "steam" else None
                con.lo, con.delay = prof, queued and owner == "steam"  # the least it takes now is the original
                e.cancel(A, "cancel:l")
                con.deliver() if con.queued else None
                eq((con.prof, con.sent[-1]["watts"]), (prof, prof), (dev, owner, queued))
            # it shrinks in the instant between being noted on disk and leaving: at the write, and at the restore
            for back in (False, True):
                e, con, clock, path = go(prof)
                e.prepare(A, offer=off, ctx=ctx), e.launch(A, ctx, "launch:2")
                con.running = True
                if back:
                    e.tick(A, 40, True)
                    steam_answer(e, con) if owner == "steam" else None
                n, held, save = len(con.sent), con.prof, e.store.save

                def shrink(data):
                    save(data)
                    con.hi = prof - 1 if back else prof - step - 1
                e.store.save = shrink
                e.cancel(A, "cancel:s") if back else e.tick(A, 40, True)
                eq((len(con.sent), con.prof), (n, held), (dev, owner, back, "in the last instant"))
                assert e.get(A)["state"] in T.RESTORE and e.get(A)["power"]["original"]["value"] == prof
            # a record that asks for more than the console has
            e, con, clock, path = go(prof)
            e.prepare(A, offer=off, ctx=ctx), e.launch(A, ctx, "launch:2")
            con.running = True
            e.tick(A, 40, True)
            steam_answer(e, con) if owner == "steam" else None
            for value, sent in ((hi, [hi]), (hi + 1, []), (2 * hi, []), (10 * hi, [])):
                d = json.loads(path.read_text())
                d[str(A)]["power"]["original"]["value"] = value
                p2 = Path(tempfile.mkdtemp(prefix="sweetspot-range-")) / "trials.json"
                p2.write_text(json.dumps(d))
                c2, clock2 = Console(lo, hi, step, prof - step, owner), Clock()
                e2 = T.Engine(p2, c2, warmup_s=240, now=clock2)
                e2.start("start:1", set())
                relaunch(e2, c2, clock2, "launch:n")
                eq(([m["watts"] for m in c2.sent], c2.prof), (sent, hi if sent else prof - step), (dev, owner, value))
                if not sent:
                    eq(json.loads(p2.read_text())[str(A)]["power"]["original"]["value"], value, "kept as it was read")


@test
def records_from_before_games_were_noted():
    """A Steam game's is still its own; a shortcut's can't be told whose it is: it never acts, and stays as it was."""
    for dev in DEVICES:
        DEVICES_PROF[0] = DEVICES[dev][3]
        snaps, prof, b = _cut_flow(dev, "steam")
        for text, value in snaps:
            old = json.loads(text)[str(A)]
            old.pop("who", None)
            e, con = _recover_from(dev, "steam", json.dumps({str(A): old}), value, prof, b)
            eq(con.prof, prof, (dev, old["state"]))
            path = Path(tempfile.mkdtemp(prefix="sweetspot-old-")) / "trials.json"
            was = json.dumps({str(SHORTCUT): {**old, "appid": SHORTCUT}, "7": "damaged", "8": {"state": "?"}, "9": {**old, "appid": A}})
            path.write_text(was)
            con, clock = Console(*DEVICES[dev][:3], b), Clock()
            con.who, con.running = "alfa", True
            e = T.Engine(path, con, warmup_s=240, now=clock)
            e.start("start:o", set())
            for g in (SHORTCUT, 9):  # (and a record under another game's id is nobody's)
                e.launch(g, CTX, "launch:o"), e.tick(g, 60, True), e.retry(g), e.cancel(g, "c"), e.close(g, None)
                eq((e.get(g), con.sent, con.prof), (None, [], b), (dev, old["state"], g))
            eq({k: v for k, v in json.loads(path.read_text()).items() if k in ("7", "8", str(SHORTCUT))},
               {k: v for k, v in json.loads(was).items() if k in ("7", "8", str(SHORTCUT))}, "untouched")


@test
def the_reading_at_the_edge_of_the_window():
    """Readings are noted in whole seconds and the window starts at a fraction of one. Read every 10 s for 14 minutes from 240 s, if they fall a second later from
    some moment on, there's a reading less: that minute's last one goes to the next, and so on, and the very last one is out of it. As many minutes all the same."""
    for late, then in ((0, 6), (0.6, 5)):
        at = [240 + 10 * i + 0.02 + (late if i > 40 else 0) for i in range(85)]
        win = T.window([], [[round(t), 11.0] for t in at], at[0], at[-1])
        eq([win["min"], [m[4] for m in win["b"]]], [14, [6] * 6 + [then] + [6] * 7], late)


@test
def the_minute_after_waking_up_is_not_in_the_window():
    """Ten minutes from 240 s, six readings a minute: five minutes at 50 and five at 60, and it slept two minutes just before one of them. The verdict leaves
    that minute out (performance.readings), and so does the window: the two say the same of the session."""
    def both(at=None, source="gamescope", start=240):
        fps = [[f, f - 2, 8, t, source, 120 if at is not None and t >= at else 0] for t in range(200, 840, 10) for f in [50 if t < 540 else 60]]
        win = T.window(fps, [[t, 11.0] for t in range(240, 840, 10)], start, 840)
        return win, E._first(win, win["min"]), P.judge(fps, 60, start)
    win, f, v = both()
    eq((f["fps"], v["fps"], f["fps_n"], [m[3] for m in win["b"]]), (60, 60, 60, [6] * 10), "awake all along: as always")
    for source in ("gamescope", "panel"):
        win, f, v = both(540, source)
        eq((f["fps"], v["fps"], v["left_out"]["resume"], f["fps_n"], v["n"]), (50, 50, 6, 54, 54), source)
        eq((win["min"], win["b"][5], win["b"][6]), (10, [None, None, None, 0, 0], [60, 58, 11.0, 6, 6]), source + ": the minute is there, with nothing in it")
    win, f, v = both(570)  # half way through a minute: what was read before is still of the game
    eq((win["b"][5][3], win["b"][6][3], f["fps_n"], v["n"]), (3, 3, 54, 54), "half of one and half of the next")
    win, f, v = both(230)  # it woke up before the window started
    eq((win["b"][0][3], f["fps_n"], v["n"]), (1, 55, 55), "what's left of that minute")
    zero = T.window([[60, 0, 8, 250, "gamescope", 0], [60, 55, 8, 260, "gamescope", 0]], [], 240, 300)
    eq(zero["b"], [[60, 0, None, 2, 0]], "one without its low is noted as it was")


@test
def watts_are_of_the_same_moments_as_the_fps():
    """15 W all along but for the minute after waking up, at 5 W. Which minute that is, only the FPS readings say (performance.waking)."""
    def window(*slept, every=30, apu=5, end=840, fps=True):
        low = lambda t: any(at <= t < at + 60 for at in slept)  # noqa: E731
        reads = [[60, 55, 8, t, "gamescope", 120 * sum(t >= at for at in slept)] for t in range(210, end, every)] if fps else []
        return T.window(reads, [[t, 5.0 if low(t) else 15.0] for t in range(240, end, apu)], 240, end), reads
    for every in (5, 10, 15, 30):
        for at in (420, 450):  # a whole minute of the window, or half of one and half of the next
            win, reads = window(at, every=every)
            f = E._first(win, 10)
            eq((win["min"], f["w"], f["apu_n"], f["fps_n"]), (10, 15.0, 108, 54 * 10 // every), f"FPS every {every} s, awake at {at}")
            eq([m[4] for m in win["b"]], [12] * 3 + ([0] + [12] * 6 if at == 420 else [6, 6] + [12] * 5), f"{every} s, {at}: only those")
    for what, slept, n in (("two apart", (420, 600), 96), ("again before the minute was over", (420, 450), 102), ("three", (300, 420, 700), None),
                           ("just before the window", (210,), 114), ("at its very end", (810,), 114)):
        win, reads = window(*slept, every=10)
        f = E._first(win, 10)
        gone = {t for t in range(240, 840, 5) for a, b in P.waking(reads) if a <= t < b}
        eq((f["w"], f["apu_n"]), (15.0, 120 - len(gone) if n is None else n), what)
    win, _ = window()
    f = E._first(win, 10)
    eq((f["w"], f["apu_n"], f["fps_n"]), (15.0, 120, 20), "awake all along: every one of them")
    win, _ = window(420, fps=False)
    f = E._first(win, 10)
    eq((f["w"], f["apu_n"], f["fps"]), (14.0, 120, None), "no FPS readings: nobody knows when it slept, and there's no comparison without them")
    eq(T.window([[60, 55, 8, 300, "gamescope"]], [[300, 5.0]], 240, 300 + 60)["b"][1], [60, 55, 5.0, 1, 1], "readings from before the sleep was noted")
    for n in (T.window([], [], 240, 840), window(420, apu=600)[0]):
        eq(len(n["b"]), 10)
    eq(E._first(T.window(window(420)[1], [], 240, 840), 10)["w"], None, "no watts: none")


@test
def too_few_watts_left_are_no_comparison():
    ctx = {**CTX, "target": 60, "fps_limit": {"value": 60, "source": "confirmed"}, "plugged": False, "power": {"source": "steam", "limit": 15, "pending": False},
           "gfx": {"state": "confirmed", "print": "g", "at_goal": True}}
    def ses(n, limit, slept):
        reads = [[60, 55, 8, t, "gamescope", 120 if slept and t >= 420 else 0] for t in range(240, 840, 30)]
        win = T.window(reads, [[t, limit - 1.0] for t in range(270, 840, 60)], 240, 840)  # ten in all, and ten are needed
        c = {**ctx, "power": {**ctx["power"], "limit": limit}}
        return {"min": 14, **E._first(win, 10), "target": 60, "at": f"d{n}", "build": "1", "ctx0": c, "ctx1": c, "win": win, "trial": {"id": "t", "n": n, "ok": True}}
    a = ses(1, 15, False)
    eq((a["apu_n"], E.power_ok(a)[0], E.compare(a, ses(2, 13, False))["comparable"]), (10, True, True))
    b = ses(2, 13, True)
    eq((b["apu_n"], E.power_ok(b)[:2], E.compare(a, b)["why"]), (9, (False, "coverage"), ["b:coverage"]), "refused as always")


@test
def equivalent_windows_and_linking_by_trial_id():
    def ses(tid, n, limit, mins, w, fps=40.0):
        b = [[fps, fps - 5, w, 2, 12] for _ in range(mins)]
        ctx = {"goal": "bateria", "target": 40, "fps_limit": {"value": 40, "source": "confirmed"}, "plugged": False,
               "power": {"source": "steam", "limit": limit, "pending": False},
               "gfx": {"state": "confirmed", "print": "g", "at_goal": True}}
        return {"min": mins + 5, "fps": fps, "fps_n": 2 * mins, "w": w, "apu_n": 12 * mins, "target": 40,
                "at": f"d{n}", "build": "1", "ctx0": ctx, "ctx1": ctx, "win": {"min": mins, "b": b},
                "trial": {"id": tid, "n": n, "confirmed": True, "graphics": "readable", "ok": True}}
    a, b = ses("t1", 1, 15, 25, 14.0), ses("t1", 2, 13, 11, 12.0)
    a["win"]["b"][20:] = [[30.0, 20, 9.0, 2, 12]] * 5  # minutes 21-25: past session 2's 11, never compared
    c = E.compare(a, b)
    eq((c["comparable"], c["trace"]["window_min"], c["w"], c["fps"]), (True, 11, [14.0, 12.0], [40.0, 40.0]))
    eq(E.compare(a, ses("t2", 2, 13, 11, 12.0))["why"], ["differs:trial"], "another trial")
    plain = dict(ses("t1", 2, 13, 11, 12.0))
    plain.pop("trial")
    plain.pop("win")
    assert not E.compare(a, plain)["comparable"], "never with an ordinary session"
    eq(E.compare(a, ses("t1", 2, 13, 9, 12.0))["why"], ["window_short"])
    # Codex review of ba6b72e, 4: only the trial's session 1 and session 2, each saved as valid
    bad = ses("t1", 2, 12, 11, 12.0)
    bad["trial"].update(ok=False, why="cancelled")
    eq(E.compare(a, bad)["why"], ["trial:b:cancelled"], "a cancelled session 2")
    eq(E.compare(a, ses("t1", 1, 12, 11, 12.0))["why"], ["trial:pair"], "two sessions 1")
    pend = ses("t1", 2, 12, 11, 12.0)
    pend["trial"].pop("ok")
    eq(E.compare(a, pend)["comparable"], False, "no saved verdict: not in the evidence")
    eq(E.compare(a, pend, provisional=True)["comparable"], True, "session 2 being judged")
    old = ses("t1", 1, 15, 25, 14.0)
    old["trial"].update(ok=False, why="coverage")
    eq(E.compare(old, b, provisional=True)["why"], ["trial:a:coverage"], "an earlier session 1 that didn't count")
    eq(E.observed([a, bad, ses("t1", 1, 12, 11, 12.0)]), [], "Measure: no pair")
    eq(len(E.observed([a, b])), 1)
    win = T.window([[40, 35, 60, 250], [41, 36, 60, 300], [39, 30, 60, 900]], [[250, 12.0], [310, 13.0]], 245, 905)
    eq((win["min"], win["b"][0], win["b"][1]), (11, [41, 35, 12.0, 2, 1], [None, None, 13.0, 0, 1]))


def run():
    failed = 0
    for t in TESTS:
        try:
            t()
            print(f"ok    {t.__name__}")
        except Exception:
            failed += 1
            print(f"FAIL  {t.__name__}")
            traceback.print_exc()
    print(f"\n{len(TESTS) - failed}/{len(TESTS)} passed")
    shutil.rmtree(TMP, True)
    return failed


if __name__ == "__main__":
    sys.exit(1 if run() else 0)
