"""What was measured, kept by what it was measured with (plan block 03). Pure: no files; main.py reads and writes it.

sessions.json is a game's history, the last 30 whatever they were played at: enough sessions at another priority push the
proof of this one out. Here each way of playing keeps its own:

    {"_v": 1, "<app id>": {"<way>": {"as": evidence.same_config, "n": …, "met": …, "below": …, "unstable": …,
                                     "first": …, "last": …, "best": sample, "q": …, "samples": [the last KEEP]}}}

"q" numbers a game's sessions as they were filed: the clock can be wrong or go back, the order they were played in can't.

A family is the game's version, console, screen, resolution, charger, priority and exact FPS; a candidate, its graphics and
limits. "as" holds both, so a proof stands only for the very same way: any of it changing starts another, and going back
finds what was measured then. Only sessions with a verdict and a context known whole get in: the rest stays history.
No paths, names nor text of the player: the graphics are a fingerprint, the program too. Older versions don't read it."""
import hashlib
import json

from . import evidence, identity, performance

V = 1            # the file's shape
ALGO = 1         # the rules a verdict was reached with (performance.py): another number, and it's measured again
KEEP = 6         # sessions kept of each way; the older ones stay in its counts and its best
WAYS = 40        # ways kept for each game, the last played
FIELDS = ("version", "device", "screen", "size", "plugged", "goal", "target")  # a family's, for whoever reads the file


def empty() -> dict:
    return {"_v": V}


def readable(d) -> bool:
    """A file of this version's shape. A newer one is never read nor written over."""
    return isinstance(d, dict) and d.get("_v") == V


def way(cfg: list) -> str:
    return hashlib.sha256(json.dumps(cfg, sort_keys=True).encode()).hexdigest()[:20]


def family(rec: dict) -> dict:
    c = rec.get("ctx0") or {}
    at = evidence.place(rec) or [None] * 3
    return dict(zip(FIELDS, (evidence.version(rec), *at, c.get("plugged"), c.get("goal"), c.get("target"))))


def sample(rec: dict) -> dict:
    p = rec["perf"]
    return {"sid": evidence.sid(rec), "algo": ALGO, "origin": "session",
            **{k: rec.get(k) for k in ("at", "min", "fps", "low", "w", "fps_n", "apu_n", "target")},
            "perf": {k: p.get(k) for k in ("state", "reasons", "stable", "poor") if k in p},
            # which session it is and its whole print, if it has them (identity.py): nothing here goes by them
            **({"id": dict(rec["id"])} if isinstance(rec.get("id"), dict) else {}), **({"whole": w} if (w := identity.short(rec)) else {})}


def fits(rec) -> list | None:
    """The way it was played, if it's proof of anything: a whole session, with its own verdict and all of it known. A controlled
    trial's isn't: it's compared with the other one of its trial only."""
    if not isinstance(rec, dict) or rec.get("mixed") or rec.get("warm") or (rec.get("trial") or {}).get("id"):
        return None
    if not isinstance(rec.get("perf"), dict) or rec["perf"].get("state") in (None, "unknown"):
        return None
    if evidence._changed(rec, ("goal", "target", "fps_limit", "plugged", "power", "gfx", "where", "version")) not in ([], ["power"]):
        return None  # (Power Control's limit may only be seen while playing: same_config says whether it's known)
    return evidence.same_config(rec)


def _better(a: dict, b: dict | None) -> bool:
    """a is the best result of a way that holds: fewer watts, or the first one."""
    if a["perf"]["state"] != "met":
        return False
    return b is None or (a.get("w") is not None and (b.get("w") is None or a["w"] < b["w"]))


def add(d: dict, appid: int, rec: dict) -> bool:
    """Files the session just played, once. → whether it did."""
    cfg = fits(rec)
    if cfg is None:
        return False
    if not isinstance(d.get(str(int(appid))), dict):
        d[str(int(appid))] = {}
    ways = d[str(int(appid))]
    e = ways.get(way(cfg))
    if not isinstance(e, dict) or e.get("algo") != ALGO:
        e = {"as": cfg, "algo": ALGO, "family": family(rec), "n": 0, "met": 0, "below": 0, "unstable": 0, "reached": 0,
             "first": rec.get("at"), "best": None, "samples": []}
    s = sample(rec)
    if any(x.get("sid") == s["sid"] for x in e["samples"]):
        return False
    s["q"] = e["q"] = 1 + max((x.get("q") or 0 for x in ways.values() if isinstance(x, dict)), default=0)
    e["n"] += 1
    e[s["perf"]["state"]] = e.get(s["perf"]["state"], 0) + 1
    e["last"] = s["at"]
    e["samples"] = [*e["samples"], s][-KEEP:]
    if _better(s, e["best"]):
        e["best"] = s
    ways[way(cfg)] = e
    for k in sorted(ways, key=lambda k: ways[k].get("q") or 0 if isinstance(ways[k], dict) else -1)[:-WAYS]:
        del ways[k]
    return True


def rebuild(sessions: dict) -> dict:
    """From the history alone: the first time, or when the file was lost. Sessions from before block 03 don't get in: they
    don't say where they were played, so they stay history."""
    d = empty()
    for a, rows in (sessions or {}).items():
        if str(a).isdigit() and isinstance(rows, list):
            for r in rows:
                try:
                    add(d, int(a), r)
                except (TypeError, ValueError, KeyError, AttributeError):
                    continue  # one unreadable row doesn't take the others with it
    return d


def alike(cfg, now: list, free: list) -> bool:
    """The same way of playing, but for what's in the free places (evidence.PLUG, WATTS)."""
    return isinstance(cfg, list) and len(cfg) == len(now) and all(a == b for i, (a, b) in enumerate(zip(cfg, now)) if i not in free)


def like(d: dict, appid: int, now: list | None, free: list) -> list:
    """The samples of the ways that are alike now (a same_config), as [(the way's own "as", sample)], as they were played."""
    ways = d.get(str(int(appid)))
    if now is None or not isinstance(ways, dict):
        return []
    out = [(e["as"], s) for e in ways.values() if isinstance(e, dict) and e.get("algo") == ALGO and alike(e.get("as"), now, free)
           for s in e.get("samples") or [] if isinstance(s, dict) and performance.verdict(s)["state"] != "unknown"]
    return sorted(out, key=lambda x: x[1].get("q") or 0)
