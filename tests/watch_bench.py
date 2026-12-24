"""Not a test: block 06's watching over the plugin's real backend (docs/design/b06/WATCHING.md), on made-up games in a folder of the run's own. Each session goes
through the backend's own steps (test_session_ids.py); as it closes, what main.py's functions read is given to advisor/observed.py, and what watching says is put next
to what today's learning really did. Only this looks: nothing of it is in the plugin."""
import asyncio
import hashlib
import itertools
import json
from pathlib import Path

import test_session_ids as B
from test_session_ids import GOAL, m  # noqa: F401

from advisor import identity, observed, watching  # noqa: E402

IO = {f: (m.GETTERS[f], m.SETTERS[f]) for f in m.GETTERS}
GPU = [97]
m.sensors.gpu_busy = lambda *a, **k: GPU[0]
m._panel_active = lambda: False
m._power_now = lambda appid, backend: {"source": "steam", "limit": (m._get_last(appid) or {}).get("steam", {}).get("watts"), "pending": False}
m.Plugin._power_backend = lambda self: "steamos-manager"
m._som_get = lambda prop="TdpLimit": {"TdpLimit": 15, "TdpLimitMin": 7, "TdpLimitMax": 30}.get(prop)


def tree() -> dict:
    """All that's kept: the plugin's data and working files, and the games'."""
    out = {}
    for root in (m.SESSIONS.parent, m.OPEN_SESSIONS.parent, m.STEAM, m.PROFILES_DIR):
        for p in sorted(root.rglob("*")):
            if p.is_file():
                st = p.stat()
                out[str(p)] = (hashlib.sha256(p.read_bytes()).hexdigest() if st.st_mode & 0o400 else None, st.st_mtime_ns, st.st_ino)
    return out


def way(a, rec: dict) -> list:
    return [a, m._rec_goal(rec) or m._game_goal(a), rec.get("target"), m.evidence.context(rec) if rec.get("ctx0") else None]


def entry(w: list) -> dict:
    """What today's learning holds for that way of playing."""
    return json.loads(json.dumps(m._tune_get(w[0], w[1], w[2], w[3]))) if w[3] else {}


def the_mark() -> str | None:
    """This installation's, if it has one: never made here, only looked at."""
    try:
        mark = m.INSTALL_MARK.read_bytes().decode("ascii", "replace").strip()
    except OSError:
        return None
    return mark if identity.is_mark(mark) else None


def gather(p, a, rec: dict, origins: dict | None = None) -> dict:
    """observed.game() from main.py's own functions, that only read. Called as the session closed, before it teaches anything."""
    goal = m._game_goal(a)
    profile = m._load_profile(a) or {}
    spec, pr = profile.get("capture"), (profile.get("presets") or {}).get(goal) or {}
    entries = [dict(f) for f in pr.get("files") or []]
    mine = set(m._load_overrides(a).get(goal) or {})
    places = {f: str(m._expand(f, a)) for f in {e["file"] for e in entries} | {spec["file"]}}

    def read(x):
        try:
            return m._read_raw(Path(x))
        except OSError:
            return None
    look = {"entries": entries, "places": places, "real": {x: str(Path(x).resolve()) for x in places.values()}, "texts": {x: read(x) for x in places.values()},
            "game_sets": (m._get_last(a) or {}).get("game_sets") or [], "fixed": sorted(mine), "captured": bool(pr.get("captured_at"))}
    try:
        look["mirrors"], values = (m._graphics_parts(a, spec, profile) or {}).get("mirrors") or {}, m._read_values(a, spec)
    except OSError:
        values = {}
    learned = entry(way(a, rec))
    try:
        table = m._optimal_table(a, goal)
        top = {r["key"]: r["optimal"] for r in m._optimal_table(a, "calidad", False).get("rows") or []} if goal == "equilibrado" else {}
    except OSError:
        table, top = {"rows": [], "scales": {}}, {}
    written, scales = {e["key"]: e.get("value") for e in entries}, table.get("scales") or {}
    skip = set()
    for r in table["rows"]:
        base = written.get(r["key"], r["optimal"])
        steps = [m.optimal.shift(scales.get(r["key"]), base, n) for n in (-1, 1)]
        if pr.get("captured_at") or r["key"] not in written and not m._tune_entry(spec, r["key"], None) \
                or any(v is not None and m._generates({"key": r["key"], "value": v, "format": spec["format"]}, profile.get("menus")) for v in steps):
            skip.add(r["key"])
    capped = {r["key"] for r in table["rows"] if r["key"] in top and not m._below(scales.get(r["key"]), written.get(r["key"], r["optimal"]), top[r["key"]])}
    dev = m.device.detect()
    lo, hi = dev["tdp_range"] if dev["known"] else p._power_range() or (None, None)
    mark = the_mark()
    return observed.game(goal, dev["id"], values, look, IO, observed.rows(table["rows"], scales, written, mine, capped, skip), learned, m.Plugin._whole(a), mark,
                         profile.get("not_in_menu") or (), {"min_w": lo, "max_w": hi, "step_w": m._tdp_step(), "fps_lower": m._fps_lower(rec.get("target") or 0)},
                         observed.learned_here(origins, way(a, rec), learned, dev["id"], mark), m.evidence.version(rec), rec.get("target"))


class Watch:
    """Looks at each session as it closes, with what's noted going out as JSON and back each time."""

    def __init__(self):
        self.seen, self.said, self.wrote, self.on, self.origins, self.failed = None, [], [], True, {}, []

    def __enter__(self):
        self.close, self.learn, self.exit, self.t = m.Plugin._close_session, m.Plugin._learn_from, m.Plugin._look_at_close, 0
        watch = self

        def close(p, a):
            rec = watch.close(p, a)
            if rec and watch.on:
                watch.look(p, a, m._sessions_all()[str(a)][-1])  # (the row as it's kept: with its identity and its whole print)
            return rec

        async def learn(p, a, rec, gone=None):
            goal, where = m._rec_goal(rec), m.evidence.context(rec)
            before = json.loads(json.dumps(m._tune_get(a, goal, rec.get("target"), where)))
            try:
                await watch.learn(p, a, rec, gone)
            except Exception as e:
                watch.failed.append(repr(e))  # (the backend only logs it: it'd look as if it had decided nothing)
                raise
            if watch.said and watch.on:
                after, last = m._tune_get(a, goal, rec.get("target"), where), watch.said[-1]
                last["real"] = decided(before, after, last["game"])
                last["moves"] = {k: v for k, v in (after.get("gfx") or {}).items() if (before.get("gfx") or {}).get(k) != v and k not in last["game"]["fixed"]}

        async def exits(p, a):
            n = len(watch.said)
            done = await watch.exit(p, a)
            if len(watch.said) > n:  # all the close may have changed what's learned, not only this session's lesson
                last = watch.said[-1]
                w = way(a, last["rec"])
                watch.origins = json.loads(json.dumps(observed.attest(watch.origins, w, last["held"], entry(w), m.device.detect()["id"], the_mark())))
            return done
        m.Plugin._close_session, m.Plugin._learn_from, m.Plugin._look_at_close = close, learn, exits
        return self

    def __exit__(self, *_):
        m.Plugin._close_session, m.Plugin._learn_from, m.Plugin._look_at_close = self.close, self.learn, self.exit
        assert not self.failed, self.failed

    def look(self, p, a, rec: dict, game: dict | None = None) -> dict:
        before = tree()
        rec = json.loads(json.dumps(rec))
        held, game = entry(way(a, rec)), game or gather(p, a, rec, self.origins)
        assert json.loads(json.dumps(game)) == game, "it's all JSON"
        self.t += 3600
        seen, r = watching.look(self.seen, rec, game, self.t)
        self.seen = json.loads(json.dumps(seen))
        now = tree()
        self.wrote += [k for k in {**before, **now} if before.get(k) != now.get(k)]
        assert r["writes"] == []
        self.said.append({"rec": rec, "game": game, "said": r, "real": None, "moves": {}, "held": held})
        return r


def decided(was: dict, now: dict, game: dict) -> dict | None:
    """What today's learning did with a session, by what it changed in tune.json: as learn.decide() says it."""
    if now.get("settled") and not was.get("settled"):
        return {"kind": "settled"}
    moved = {k for k, v in (now.get("gfx") or {}).items() if (was.get("gfx") or {}).get(k) != v}
    if moved:
        r = next(r for r in game["rows"] if r["key"] in moved)
        base, to = game["values"][r["key"]], now["gfx"][r["key"]]
        steps = next(n for n in (-1, 1, -2, 2, -3, 3) if m._same_value(m.optimal.shift(r["scale"], base, n), to))
        return {"kind": "gfx", "key": r["key"], "steps": steps}
    if now.get("watts") != was.get("watts"):
        return {"kind": "power", "watts": now["watts"]}
    note, fps = (now.get("note") or {}).get("kind"), (now.get("note") or {}).get("fps")
    # (each time it decides something its votes start over, though it's the note that was already there)
    return {"kind": note, **({"fps": fps} if note == "cant_reach" else {})} if note and was.get("votes") and now.get("votes") == [] else None


TEXT = "[Video]\nShadowQuality=3\nReflectionQuality=3\nTextureQuality=3\nVSync=1\nScreenWidth=1920\nScreenHeight=1080\nFullscreen=1\n[Audio]\nMusic=7\n"
S, R, T = B.S, B.R, B.T
LAUNCHES = itertools.count(5000000)  # each one is another launch
LEVELS = {"0": "Low", "1": "Medium", "2": "High", "3": "Ultra"}


def game(values=((S, "3"), (R, "3")), text=TEXT, limit=15, **more) -> int:
    """A made-up game, optimized for its priority, with its FPS limit and its power limit in force."""
    a = B.game(text, values, **more)
    f = m.PROFILES_DIR / f"{a}.json"
    d = json.loads(f.read_text())
    for e in d["presets"][GOAL]["files"]:
        e["options"] = LEVELS
    d["capture"]["keys"] = [S, R, T]
    f.write_text(json.dumps(d))
    fps = m._game_fps(a, GOAL)
    r = asyncio.run(m.Plugin().apply_graphics(a, GOAL))
    assert r["ok"], r
    m._set_last(a, steam={"fps": fps, "watts": limit}, fps_cap=fps)
    return a


def play(a, share=0.8, gpu=97, p=None, watts=10.0, launch=None, **k):
    """One session at that share of its target."""
    B.LAUNCH[a] = launch or next(LAUNCHES)
    GPU[0], m._apu_watts = gpu, lambda: watts
    B.run(B.play(p or B.plugin(), a, fps=round(m._game_fps(a, GOAL) * share), **k))
