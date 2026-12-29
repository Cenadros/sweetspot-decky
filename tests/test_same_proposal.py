"""What the backend proposes and what the panel makes of it are one thing (plan blocks 04 and 08): with a graphics value the player edited, automatic ones and learned ones, by
Steam's power, SweetSpot's helper, a Power Control with a fixed limit and one with an Auto-TDP. Made-up games, power and Power Control (test_session_ids.py's
folder): no hardware, no Steam. tests/frontend/fixtures/same_proposal.json is the backend's own answers, for tests/frontend/same_proposal.test.ts to
read with the panel's own code; made again with SWEETSPOT_FIXTURES=1.  Usage: python3 tests/test_same_proposal.py"""
import json
import os
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import test_session_ids as h  # noqa: E402

m, t, eq, run, GOAL = h.m, h.t, h.eq, h.run, h.GOAL
FIXTURE = Path(__file__).parent / "frontend" / "fixtures" / "same_proposal.json"
GLOBAL, WORDS = 24, "[Video]\nShadowQuality=High\nTextureQuality=High\nReflectionQuality=High\nEffectsQuality=High\nVSync=true\n"
TESTS: list = []


def test(f):
    TESTS.append(f)
    return f


def file_of(a) -> Path:
    """The game's settings, where they'd be found with nobody's help if there's no profile."""
    return h.file_of(a) if (m.PROFILES_DIR / f"{a}.json").exists() else h.file_of(a).parents[1] / f"AppData/Local/Game{a}/settings.ini"


def manual() -> int:
    """A graphics value of the player's own. (Their own watts are a limit they set: "the player's", in ways())"""
    a = h.game()
    run(m.Plugin().set_override(a, GOAL, h.S, "0"))
    return a


def automatic() -> int:
    a = h.game(WORDS)
    (m.PROFILES_DIR / f"{a}.json").unlink()  # nobody has written one: its file is found and its values worked out
    found = file_of(a)
    found.parent.mkdir(parents=True)
    h.file_of(a).rename(found)
    return a


def learned() -> int:
    a = h.game()
    m._update_tune(a, GOAL, lambda x: x.update(watts=13, gfx={h.R: "1"}, new=[h.R], place=[m.device.detect()["id"], "own", None]))
    return a


SOURCES = {"manual": manual, "automatic": automatic, "learned": learned}


READ = ("value", "auto", "fps", "now", "own", "by", "source", "blocked")  # of the proposal's power, what src/power.ts goes by


class Console:
    """A game's power as each one has it. by: "steamos-manager" | "helper" | "fixed" | "auto" (these two, Power Control's)."""

    def __init__(self, a: int, by: str, running: bool = False):
        self.a, self.by, self.panel, self.running = a, by, by in ("fixed", "auto"), running
        self.fps = m._game_fps(a, GOAL)
        self.everybodys = GLOBAL
        self.game = None  # Power Control's own profile of the game: {"pl1", "auto", "target_fps"}
        p = self.p = m.Plugin()
        p._sessions = {a: {"closing": False}} if running else {}
        m._panel_active = lambda: self.panel
        p._power_backend = lambda: None if self.panel else by
        p._native_ok = lambda: not self.panel
        p._power_read = lambda: {"current": self.everybodys, "min": 7, "max": 35}
        p._steam_sync = lambda appid: None
        p._put_limit = lambda appid, ses, watts: bool(m._set_last(appid, native_asked=watts, native_written=watts)) or True  # a made-up helper, that takes what it's asked
        m._set_last(a, panel_left=None, obs={}, steam={}, steam_pending={}, steam_player={}, player_watts=None, limits_for={}, native_asked=None, native_written=None)
        m.NATIVE_TDP.write_text("{}")
        m.PDC_PENDING.unlink(missing_ok=True)

    def panels(self) -> dict | None:
        """Power Control's two answers, as src/pdc.ts asks for them."""
        if not self.panel:
            return None
        # it doesn't list one that's equal to everybody's; of the game that's open it says that it has its own (src/pdc.ts)
        alike = bool(self.game) and not self.game["auto"] and self.by == "fixed" and self.game["pl1"] == self.everybodys
        rows = [{"appid": "1000000", "tdp": {**self.game, "follows_global": False}}] if self.game and not alike else []
        return {"list_game_profiles": rows, "get_tdp_state": {
            "supported": True, "appid": "1000000" if self.running else None, "global_watts": self.everybodys, "global_auto_config": {"enabled": self.by == "auto"},
            "limits": {"min": 7, "max": 25}, "manual_max_ac": 30, "tdp_control_enabled": True, "has_game_profile": self.running and bool(self.game),
            "follows_global": not (self.running and self.game)}}

    def saw(self) -> dict | None:
        """What the panel tells the backend it saw there. The frontend's test works it out with the panel's code: it has to be this."""
        if not self.panel:
            return None
        g = self.game or {}
        auto = bool(g.get("auto")) if g else self.by == "auto"
        return {"backend": "panel", "writable": True, "owner": None, "current": g.get("pl1", self.everybodys), "own": bool(g), "auto": auto, "fps": g.get("target_fps") if auto else None,
                "suggest": None}

    def has(self, watts, whose: str, fps=None):
        """The game has a limit of its own. whose: "sweetspot" | "player" | "before" (the player's, from before SweetSpot's)."""
        ours = whose == "sweetspot"
        if self.panel:
            self.game = {"pl1": watts, "auto": self.by == "auto", "target_fps": fps}
            m._set_last(self.a, panel_left={"watts": watts, "fps": fps} if ours else None)
        elif self.by == "helper":
            m.NATIVE_TDP.write_text(json.dumps({str(self.a): watts}))
            m._set_last(self.a, native_asked=watts, native_written=watts)
        else:
            before = whose == "before"  # theirs, and SweetSpot never had one
            m.NATIVE_TDP.write_text("{}" if before else json.dumps({str(self.a): watts if ours else watts + 1}))
            m._set_last(self.a, **({"player_watts": watts} if before else {"steam": {"watts": watts, "fps": 0}, "steam_player": {} if ours else {"watts": True}}))

    async def look(self, name: str) -> dict:
        """The game as the panel loads it and as it's judged once it has said what it saw."""
        G = await self.p.get_game(self.a)
        ev = await self.p.game_state(self.a, {"power": self.saw()}) if self.panel else G["eval"]
        said = ev["proposal"][GOAL]["parts"]
        out = {"name": name, "part": {k: said["power"][k] for k in READ}, "config": ev["config"].get("power"),
               "offered": "power" in next((x["parts"] for x in ev["state"]["actions"] if x["id"] == "optimize"), []),
               "fps": {"user": G["fps_target"], "auto": G["auto_fps"][GOAL], "proposed": said["fps_limit"]["value"], "compared": ev["config"]["fps_limit"]["recommended"]},
               "saw": self.saw(), "panel": self.panels(), "native": None if self.panel else await self.p.native_tdp_state(self.a),
               "pending": {k: e.get(k) for k in ("watts", "fps", "tried")} if (e := await self.p.tdp_pending_entry(self.a) if self.panel else None) else None}
        return json.loads(json.dumps(out).replace(str(self.a), "1000000"))

    async def optimize(self, seen: dict):
        """What's proposed is written, by whoever does it: the panel in Power Control, the backend in the rest."""
        x, asked = seen["part"], {"goal": GOAL, "target": self.fps, "w": seen["part"]["value"]}
        if not self.panel:
            assert await self.p.set_native_tdp(self.a, x["value"], asked)
        elif not self.running:
            assert await self.p.set_tdp_pending(self.a, str(self.a), x["value"], x["fps"], asked) not in (False, "unknown")
        else:
            assert await self.p.asked_stands(self.a, asked, {"own": bool(self.game), "current": (self.game or {}).get("pl1", self.everybodys), "auto": x["auto"],
                                                             "fps": (self.game or {}).get("target_fps")}) is True
            self.game = {"pl1": x["value"], "auto": x["auto"], "target_fps": x["fps"]}
            await self.p.panel_left(self.a, {"watts": x["value"], "fps": x["fps"]})


def ways(make, by: str) -> list:
    """Each way that one game may have its power, and the same once Optimize has written what was proposed."""
    out = []
    for running in (False, True):
        for name in ("none", "another", "in place", "the player's", "the player's, the same", *(("the player's, from before", "the player's, from before, the same") if by == "steamos-manager" else ()),
                     "everybody's, the same", *(("in place, moved by itself",) if by == "auto" else ())):
            c = Console(make(), by, running)
            want = run(c.look(""))["part"]["value"]
            fps = c.fps if by == "auto" else None
            if name.startswith("the player's") and by == "helper":
                continue  # (the helper has only what SweetSpot asked it for)
            if name.startswith("everybody's"):
                c.everybodys = want  # the console's limit is what's proposed, and the game has none of its own
            elif name != "none":
                same = name.startswith("in place") or name.endswith("the same")
                c.has(want - 4 if "moved" in name else want if same else want + 5, "before" if "before" in name else "player" if "player" in name else "sweetspot", fps if fps is None or same else fps - 7)
            seen = run(c.look(f"{by}, {'open' if running else 'closed'}: {name}"))
            out.append(seen)
            if seen["offered"]:
                run(c.optimize(seen))
                out.append(run(c.look(seen["name"] + ", then Optimize")))
    return out


_made: dict = {}


def answers() -> dict:
    """{where the values come from: the backend's answers}"""
    if not _made:
        real = m._panel_active
        try:
            for source, make in SOURCES.items():
                _made[source] = [x for by in ("steamos-manager", "helper", "fixed", "auto") for x in ways(make, by)]
        finally:
            m._panel_active = real
    return _made


def limits() -> list:
    """The FPS limit in each way it may be: asked for as the panel does, and as Steam says it holds it."""
    def steam(a, fps, by_player=False):
        m._set_last(a, steam={"fps": fps}, steam_pending={}, steam_player={"fps": True} if by_player else {})
    out, real = [], m._panel_active
    try:
        for running in (False, True):
            for name in ("none", "waits", "another waits", "in place", "another in place", "the player's", "the player's, the same", "the player took it off", "taken off", "of an earlier version"):
                c = Console(h.game(), "steamos-manager", running)
                a, fps = c.a, c.fps
                if name in ("waits", "in place", "taken off"):
                    assert run(c.p.set_fps_cap(a, fps, {"goal": GOAL, "target": fps}))
                elif name not in ("none", "of an earlier version"):
                    assert run(c.p.set_fps_cap(a, fps - 7))
                if name == "of an earlier version":
                    m._set_last(a, fps_cap=fps, steam=None, steam_pending=None)
                    m._change_last(a, lambda x: (x.pop("steam_pending", None), x.pop("steam", None)))
                elif name in ("in place", "another in place"):
                    steam(a, fps if name == "in place" else fps - 7)
                elif name.startswith("the player"):
                    steam(a, {"the player's": fps - 12, "the player's, the same": fps}.get(name, 0), True)
                elif name == "taken off":
                    steam(a, fps)
                    assert run(c.p.set_fps_cap(a, None))
                G = run(c.p.get_game(a))
                ev = G["eval"]
                out.append({"name": f"{'open' if running else 'closed'}: {name}", "user": G["fps_target"], "auto": G["auto_fps"], "cap": G["fps_cap"], "config": ev["config"]["fps_limit"],
                            "offered": "fps_limit" in next((x["parts"] for x in ev["state"]["actions"] if x["id"] == "optimize"), [])})
    finally:
        m._panel_active = real
    return out


def ladders() -> list:
    """The FPS that the backend tells of each priority, on every console there's a made-up one of: the console's own, a documented reference's, one that was
    already in use and the player's number."""
    out, was = [], os.environ["SWEETSPOT_SYSROOT"]
    try:
        for name, root in sorted(t.ROOTS.items()):
            os.environ["SWEETSPOT_SYSROOT"] = str(root)
            dev = m.device.detect()
            for kind in ("priority", "reference", "held", "player"):
                a = h.game()
                if kind == "reference":
                    f = m.PROFILES_DIR / f"{a}.json"
                    d = json.loads(f.read_text())
                    d["presets"][GOAL]["target_fps"] = 45
                    f.write_text(json.dumps({**d, "device": dev["id"], "provenance": {"source": "bundled"}}))
                elif kind == "held":
                    m._set_last(a, auto_fps={GOAL: {"fps": 33, "device": dev["id"]}})
                elif kind == "player":
                    run(m.Plugin().set_fps_target(a, 50))
                G = run(m.Plugin().get_game(a))
                out.append({"device": name, "kind": kind, "max_hz": dev["max_hz"], "user": G["fps_target"], "auto": G["auto_fps"],
                            "proposed": {g: x["parts"]["fps_limit"]["value"] for g, x in G["eval"]["proposal"].items()}})
    finally:
        os.environ["SWEETSPOT_SYSROOT"] = was
    return out


@test
def what_the_frontend_reads_is_what_the_backend_says():
    now = {"ladders": ladders(), "limits": limits(), "answers": answers()}
    if os.environ.get("SWEETSPOT_FIXTURES"):
        lines = lambda xs: "[\n" + ",\n".join(" " + json.dumps(x) for x in xs) + "\n]"  # noqa: E731
        FIXTURE.write_text('{"ladders": ' + lines(now["ladders"]) + ',\n"limits": ' + lines(now["limits"]) + ',\n"answers": {' + ",\n".join(f"{json.dumps(k)}: {lines(v)}" for k, v in now["answers"].items()) + "}}\n")
    eq(json.loads(FIXTURE.read_text()), json.loads(json.dumps(now)), "made again with SWEETSPOT_FIXTURES=1")


@test
def each_source_is_the_one_it_says():
    first = {k: v[0]["part"] for k, v in answers().items()}
    eq({k: [x["source"], x["value"]] for k, x in first.items()},
       {"manual": ["profile", 15], "automatic": ["profile", m.device.detect()["tdp_defaults"][GOAL]], "learned": ["local", 13]})


@test
def the_fps_are_the_ones_proposed():
    for x in ladders():
        told = {g: x["user"] or a["fps"] for g, a in x["auto"].items()}
        eq([sorted(told), told], [sorted(m.optimal.GOALS), {g: x["proposed"][g] for g in told}], f"{x['device']}, {x['kind']}")
        known = x["device"] != "unknown"  # (a reference is of a console with a name)
        want = {"priority": "priority", "reference": "reference" if known else "priority", "held": "held", "player": "priority"}[x["kind"]]
        eq([x["auto"][GOAL]["from"], x["user"]], [want, 50 if x["kind"] == "player" else None], f"{x['device']}, {x['kind']}")


@test
def whats_compared_is_whats_proposed():
    for source, xs in answers().items():
        for x in xs:
            what, part, c = f"{source}, {x['name']}", x["part"], x["config"]
            if part["blocked"]:
                assert c in (None, {"no_recommendation": True}) and not x["offered"], (what, c)
                continue
            if "moved by itself" in x["name"]:
                eq([c["matches"], x["part"]["now"] != x["part"]["value"]], [True, True], what + ": it goes by its target")
            if x["name"].endswith("everybody's, the same"):
                eq([part["own"], x["offered"]], [False, True], what)
            eq([c["recommended"], c.get("fps")], [part["value"], part["fps"]], what)
            eq(x["offered"], not c["matches"] and "wait" not in c, what + ": it's offered while it isn't there nor on its way")
            if x["name"].endswith("then Optimize"):
                eq(x["offered"], False, what + ": and no more once it's written")


@test
def the_rows_are_whats_written():
    """The preview, the column, what's counted and the file, for the same three."""
    for source, make in SOURCES.items():
        a = make()
        c = Console(a, "steamos-manager")
        G, table = run(c.p.get_game(a)), run(c.p.get_optimal(a, GOAL))
        rows, cfg = G["diffs"][GOAL], G["eval"]["config"]["graphics"]
        assert any(r["changed"] for r in rows), f"{source}: nothing to write, so nothing's checked"
        eq(sorted([r["label"], r["now"], r["new"], r["changed"]] for r in rows), sorted([r["label"], r["yours_text"], r["optimal_text"], not r["ok"]] for r in table["rows"]), source)
        eq([cfg["todo"], cfg["known"]], [sum(r["changed"] for r in rows), len(rows)], source)
        r = run(c.p.apply_graphics(a, GOAL, G["proposals"][GOAL], {"goal": GOAL, "target": c.fps}))
        eq(r["ok"], True, source)
        text = file_of(a).read_text()
        for f in G["profile"]["presets"][GOAL]["files"]:
            assert m._same(m.GETTERS["ini"](text, f["key"]), f["value"]), (source, f["key"])
        eq([r["label"] for r in run(c.p.get_game(a))["diffs"][GOAL] if r["changed"]], [], source + ": nothing left")


def main():
    bad = 0
    for f in TESTS:
        try:
            f()
        except Exception as e:  # noqa: BLE001
            bad += 1
            tb = e.__traceback__
            while tb.tb_next and tb.tb_next.tb_frame.f_code.co_filename == __file__:
                tb = tb.tb_next
            print("FAIL ", f.__name__, tb.tb_lineno, type(e).__name__, str(e)[:900])
    print(f"{len(TESTS) - bad}/{len(TESTS)} passed")
    sys.exit(bool(bad))


if __name__ == "__main__":
    main()
