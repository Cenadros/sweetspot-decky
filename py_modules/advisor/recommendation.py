"""One proposal to show, apply and check (plan block 04, docs/design/b04). Pure: no files, no console; whoever calls it brings
what each source says. Nothing reads it yet: it's step 1, to be compared with what the panel decides on its own.

Who wins, first that has something to say:
  "player"    a value of the player's own (set here, captured, or their limit in Power Control or Steam). Never written over
  "local"     learned from sessions played as it's played now
  "estimate"  learned elsewhere or before block 03, and the old lab's results
  "profile"   the game's profile or the goal's own values
Power Control's suggestion of fewer watts never decides: it's margin nobody verified. It's told as a source that disagrees."""
import hashlib
import json

SOURCES = ("player", "local", "estimate", "profile")
CONFIDENCE = {"local": "learned", "estimate": "estimated", "profile": "reference", "player": "own"}


def _w(x) -> int | float | None:
    """Watts as they are (never rounded: 15.5 isn't 15); None for anything that isn't a possible number of them."""
    ok = isinstance(x, (int, float)) and not isinstance(x, bool) and x == x and 0 < x < 1000
    return (int(x) if x == int(x) else x) if ok else None


def _pick(said: list) -> tuple:
    """[(source, value, why)] in order of who wins → (the winner or None, the ones that said something else)."""
    said = [s for s in said if s[1] is not None]
    if not said:
        return None, []
    return said[0], [{"source": s, "value": v, "why": w} for s, v, w in said[1:] if v != said[0][1]]


def power(fps: int, profile=None, tune: dict | None = None, lab: dict | None = None, limit: dict | None = None,
          suggest=None, proven: bool = False) -> dict:
    """The power limit. tune: what learning holds ({"watts", "inherited"}); lab: the old lab's result ({"best", "target"}), only
    an estimate and only at its FPS target; limit: the one in force ({"watts", "auto", "fps", "by": "player" | "sweetspot" |
    None}), None when the game has none of its own. A limit nobody knows who set is the player's: it's never written over on a
    guess. suggest: Power Control's."""
    tune, limit = tune or {}, limit or {}
    has = limit.get("watts") not in (None, 0) or bool(limit.get("auto"))  # (one that makes no sense is one, all the same)
    theirs = has and limit.get("by") != "sweetspot"
    learned = _w(tune.get("watts"))
    said = [("estimate" if tune.get("inherited") else "local", learned, tune.get("inherited") or "sessions"),
            ("estimate", _w((lab or {}).get("best")) if (lab or {}).get("target") == fps else None, "lab"),
            ("profile", _w(profile), "profile")]
    said.sort(key=lambda s: SOURCES.index(s[0]))
    best, others = _pick(said)
    if (s := _w(suggest)) is not None and best and s != best[1]:
        others.append({"source": "power_control", "value": s, "why": "not_verified"})
    now = None if limit.get("auto") else _w(limit.get("watts"))
    if theirs and not (best and not limit.get("auto") and now == best[1]):
        # what SweetSpot would use is said, and it's the player who changes it
        if best:
            others.insert(0, {"source": best[0], "value": best[1], "why": best[2]})
        return {"value": now, "auto": bool(limit.get("auto")), "now": now, "source": "player", "why": "own_limit", "confidence": "own",
                "blocked": "player_limit", "differs": False, "disagree": others}
    if best is None:
        return {"value": None, "auto": False, "now": now, "source": None, "why": None, "confidence": None, "blocked": "no_recommendation",
                "differs": None, "disagree": others}
    return {"value": best[1], "auto": False, "now": now, "source": best[0], "why": best[2],
            "confidence": "proven" if proven and best[1] == now else CONFIDENCE[best[0]], "blocked": None,
            "differs": now != best[1] or bool(limit.get("auto")), "disagree": others}


def fingerprint(ctx: dict, parts: dict) -> str:
    """The proposal's identity: what it's for, and what it would leave written. Not what's there now, nor what others say: that
    changing doesn't make it another one."""
    raw = {"ctx": ctx, "parts": {k: [p.get("value"), p.get("auto"), p.get("blocked")] for k, p in sorted(parts.items())}}
    return hashlib.sha256(json.dumps(raw, sort_keys=True, ensure_ascii=False).encode()).hexdigest()[:16]
