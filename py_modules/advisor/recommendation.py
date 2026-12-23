"""One proposal to show, apply and check (plan block 04, docs/design/b04). Pure: no files, no console; whoever calls it brings
what each source says (main.py, _propose). The panel shows and writes what comes out of here; it decides nothing.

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
SURE = {"measured": "measured", "documented": "documented", "estimate": "estimated"}  # what the profile's watts are, when it's known


def _w(x) -> int | float | None:
    """Watts as they are (never rounded: 15.5 isn't 15); None for anything that isn't a possible number of them."""
    ok = isinstance(x, (int, float)) and not isinstance(x, bool) and x == x and 0 < x < 1000
    return (int(x) if x == int(x) else x) if ok else None


def within(w, span) -> bool:
    """A number of watts a range takes. span: (lowest, highest); None: not known, and then it says nothing for or against."""
    return span is None or span[0] <= w <= span[1]


def _pick(said: list) -> tuple:
    """[(source, value, why)] in order of who wins → (the winner or None, the ones that said something else)."""
    said = [(s, round(v), w) for s, v, w in said if v is not None]  # (whole watts: what can be asked for)
    if not said:
        return None, []
    return said[0], [{"source": s, "value": v, "why": w} for s, v, w in said[1:] if v != said[0][1]]


def power(fps: int, profile=None, tune: dict | None = None, lab: dict | None = None, limit: dict | None = None,
          suggest=None, proven: bool = False, auto: bool = False, seen: bool = True, basis: dict | None = None,
          span: tuple | None = None, nameless: bool = True, device: str | None = None) -> dict:
    """The power limit. tune: what learning holds ({"watts", "inherited"}); lab: the old lab's result ({"best", "target"}), only
    an estimate and only at its FPS target; limit: the game's own one in force ({"watts", "auto", "fps", "by": "player" |
    "sweetspot" | None}), None when it has none. A limit nobody knows who set is the player's: it's never written over on a guess.
    suggest: Power Control's. auto: Power Control runs an Auto-TDP for this game (its own, SweetSpot's, or everybody's): it's kept,
    with the FPS target, and the watts are where it starts. basis: what the profile's watts stand on (firstguess.watts: "sure", "why", "at"), told only
    when they're the ones proposed, or there are none. seen: the limit in force is known; if not, nobody can say it differs.
    span: the watts this device takes: a source that says others isn't its, and the next one speaks ("dropped" tells). What was
    learned here may go as far as it was played ("played", in tune). device: this one's id; a source that names any other isn't its,
    whatever its watts. nameless: one that doesn't say on what device it was measured still counts; on one nobody
    knows it doesn't. (A limit kept from before was looked at by who says it's kept.)
    → "value" and "auto"/"fps" are what's shown and what's written, or "blocked" says why nothing is."""
    tune, limit = tune or {}, limit or {}
    has = limit.get("watts") not in (None, 0) or bool(limit.get("auto"))  # (one that makes no sense is one, all the same)
    auto = bool(limit.get("auto")) if has else auto
    learned = _w(tune.get("watts"))
    lab, dropped = lab or {}, []

    def keep(source, v, played=None, whose=None):
        """whose: (the device it says it was measured on), for a source that carries it; the others were told apart by who brings them."""
        if v is None:
            return None
        why = None if whose is None else "nameless" if not whose[0] and not nameless else "other_device" if whose[0] and whose[0] != device else None
        why = why or (None if within(v, span) or played and within(v, played) else "out_of_range")
        if why:
            dropped.append({"source": source, "value": v, "why": why})
        return None if why else v
    learned = keep("local", learned, tune.get("played"))
    said = [("estimate" if tune.get("inherited") else "local", learned, tune.get("inherited") or "sessions"),
            ("estimate", keep("lab", _w(lab.get("best")), whose=(lab.get("device"),)) if lab.get("target") == fps else None, "lab"),
            ("profile", _w(profile) if (basis or {}).get("why") == "kept" else keep("profile", _w(profile)), "profile")]
    said.sort(key=lambda s: SOURCES.index(s[0]))
    best, others = _pick(said)
    if (s := _w(suggest)) is not None and best and s < best[1]:
        others.append({"source": "power_control", "value": s, "why": "not_verified"})
    now = _w(limit.get("watts"))
    # with an Auto-TDP the watts move by themselves: its target is what's compared
    same = best is not None and has and (limit.get("fps") == fps if auto else now == best[1])
    out = {"now": now if has else None, "own": has, "by": (limit.get("by") or "player") if has else None, "auto": auto, "fps": fps if auto else None, **({"dropped": dropped} if dropped else {})}
    if has and limit.get("by") != "sweetspot" and not same:
        # what SweetSpot would use is said, and it's the player who changes it
        if best:
            others.insert(0, {"source": best[0], "value": best[1], "why": best[2]})
        return {**out, "value": now, "fps": limit.get("fps") if auto else None, "source": "player", "why": "own_limit", "confidence": "own",
                "blocked": "player_limit", "differs": False, "disagree": others}
    if best is None:
        return {**out, "value": None, "source": None, "why": None, "confidence": None, "blocked": "no_recommendation", "differs": None,
                "disagree": others, **({"basis": basis} if basis else {})}
    return {**out, "value": best[1], "source": best[0], "why": best[2],
            "confidence": "proven" if proven and same else SURE.get((basis or {}).get("sure"), CONFIDENCE["profile"]) if best[0] == "profile" else CONFIDENCE[best[0]],
            "blocked": None, "differs": (not same) if seen else None, "disagree": others, **({"basis": basis} if basis and best[0] == "profile" else {})}


def fingerprint(ctx: dict, parts: dict) -> str:
    """The proposal's identity: what it's for, and what it would leave written. Not what's there now, nor what others say: that
    changing doesn't make it another one."""
    raw = {"ctx": ctx, "parts": {k: [p.get("value"), p.get("auto"), p.get("fps"), p.get("blocked")] for k, p in sorted(parts.items())}}
    return hashlib.sha256(json.dumps(raw, sort_keys=True, ensure_ascii=False).encode()).hexdigest()[:16]
