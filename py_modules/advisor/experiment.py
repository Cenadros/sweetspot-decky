"""An experiment's life, from its offer to its end (plan block 06, docs/design/b06/INTEGRATION.md). Pure and only simulated: nothing calls
it. Each function takes what's noted and what happened, and gives back what would be noted. None writes a setting, a limit nor a file, and
none asks for it: what's left for the player to accept comes out as an offer (outcome).

offered → accepted → applied → ended, and "paused" besides, with why. Only from accepted to the end does it hold today's learning."""
import copy

from . import gains, identity, performance

V = 1
OPEN = ("accepted", "applied")
IDLE_S = 14 * 24 * 3600  # with no comparable progress
FIELDS = ("build", "goal", "target", "fps_limit", "plugged", "power_source", "power_limit", "graphics_state", "device", "screen", "size", "version", "frame_generation")


def _new(x: dict, **k) -> dict:
    return {**copy.deepcopy(x), **k}


def _with_scene(rec: dict, place: str | None) -> dict:
    """The record with the place the player confirmed for it, or with none: not another's nor one it brought from elsewhere."""
    trial = {k: v for k, v in (rec.get("trial") or {}).items() if k != "scene"}
    if place:
        trial["scene"] = place
    return {**{k: v for k, v in rec.items() if k != "trial"}, **({"trial": trial} if trial else {})}


def _why_not(x: dict, rec: dict, side: int) -> str | None:
    """Why a session doesn't count for a side (0, the reference; 1, the candidate)."""
    if not identity.whole(rec):
        return "identity_in_doubt"
    if identity.names(rec) & set(x["counted"]):
        return "already_counted"
    ctx = gains.context(rec)
    if ctx is None:
        return "context_unknown"
    if ctx != x["context"]:
        return "another_context"
    if gains.unstable(rec):
        return "changed_while_played"
    if not gains.power_fixed(rec):
        return "power_not_fixed"
    if performance.verdict(rec)["state"] == "unknown":
        return "no_verdict"
    return None if gains.print_of(rec) == x["prints"][side] else "other_graphics"


def offer(id_: str, exp: dict, reference: dict, prints: list, context: list, history: list = ()) -> dict:
    """What's noted when it's offered. exp: gains.propose()'s. reference: {key: value} of the keys it moves, as they are now: the last valid
    state. prints: [the reference's, the candidate's]. history: earlier sessions, oldest first: the reference's are the last ones that
    count, however they went."""
    x = {"v": V, "id": id_, "state": "offered", "exp": copy.deepcopy(exp), "reference": {k: reference[k] for k in exp["keys"]}, "prints": list(prints), "context": list(context),
         "sides": [[], []], "before": [], "counted": [], "thrown": [], "place": None, "paused": None, "gone": 0, "seen": None, "edited": [], "end": None}
    for r in history:
        r = _with_scene(r, None)
        if _why_not(x, r, 0) is None:
            x["sides"][0].append(r)
            x["counted"] = sorted({*x["counted"], *identity.names(r)})
    x["sides"][0] = x["sides"][0][-gains.MOST:]
    return x


def holds_learning(x: dict | None) -> bool:
    """Today's learning recommends nothing new meanwhile. Never for one that was only offered, nor once it ended."""
    return bool(x) and x.get("state") in OPEN


def _clock(x: dict, now: float) -> dict:
    """The time gone by with no progress. A date before the last one adds nothing, takes nothing, and is the one to count from."""
    seen = x["seen"]
    return {**x, "gone": x["gone"] + max(0, now - seen) if seen is not None else x["gone"], "seen": now}


def tick(x: dict, now: float) -> dict:
    """Time goes by, whatever it's paused for."""
    if x["state"] not in OPEN:
        return x
    x = _clock(_new(x), now)
    return _finish(x, "idle") if x["gone"] >= IDLE_S else x


def accept(x: dict, now: float, place: str | None = None) -> dict:
    """The player accepts it, naming a place or not. With one, the reference is played again too: its sessions from before have none."""
    if x["state"] != "offered":
        return x
    x = _new(x, state="accepted", gone=0, seen=now, place=(str(place).strip()[:80] or None) if place else None)
    if x["place"]:
        x["before"], x["sides"][0] = x["sides"][0], []
    return x


def withdraw(x: dict) -> dict | None:
    """Learning, or the player, does without an offer nobody accepted: nothing is left of it."""
    return None if x["state"] == "offered" else x


def may_apply(x: dict) -> bool:
    """The reference has the sessions it needs: the change can be offered to be applied now."""
    return x["state"] == "accepted" and not x["paused"] and len(x["sides"][0]) >= gains.NEED


def applied(x: dict, now: float) -> dict:
    """The player applied the change, and it was read back from the file."""
    return _clock(_new(x, state="applied"), now) if may_apply(x) else x


def seen_context(x: dict, ctx: list | None, now: float) -> dict:
    """What it would be played with now. Another version of the game ends it; anything else pauses it, till it's back."""
    x = tick(x, now)
    if x["state"] not in OPEN:
        return x
    if ctx is None:
        return _new(x, paused=["unknown"])
    if gains.build_of(ctx) != gains.build_of(x["context"]):
        return _finish(_new(x), "another_version")
    a, b = ([*c, *[None] * (len(FIELDS) - len(c))] for c in (x["context"], ctx))
    return _new(x, paused=[n for n, p, q in zip(FIELDS, a, b) if p != q] or None)


def session(x: dict, rec: dict, now: float, here: bool | None = None, since: bool = True) -> dict:
    """A session closed. here: the player says it was played at the place (True), that it wasn't (False), or nothing (None): only yes is
    yes. since: it was opened after what it's for (the acceptance, or the change applied and read back)."""
    x = tick(x, now)
    if x["state"] not in OPEN:
        return x
    x = _new(x)
    side = 1 if x["state"] == "applied" else 0
    rec = _with_scene(rec, x["place"] if here is True else None)
    why = "opened_before" if not since else _why_not(x, rec, side) or ("enough" if len(x["sides"][side]) >= gains.MOST else None)
    if why:
        x["thrown"] = [*x["thrown"], {"names": sorted(identity.names(rec)), "why": why}][-20:]  # it's kept in the history; here, only why
        return x
    x["sides"][side].append(copy.deepcopy(rec))
    x["counted"] = sorted({*x["counted"], *identity.names(rec)})
    x.update(gone=0, paused=None)  # (it counted: it was played as it should)
    res = gains.compare(*x["sides"], prints=tuple(x["prints"]))
    if res.get("confidence") == "strong" and res["state"] in ("better", "worse", "same"):
        return _finish(x, "concluded")
    return _finish(x, "three_each") if all(len(s) >= gains.MOST for s in x["sides"]) else x


def edited(x: dict, keys) -> dict:
    """The player changed, captured or restored some settings by themselves. One of the experiment's ends it, and stays as they left it."""
    mine = sorted(set(keys) & set(x["exp"]["keys"]))
    if not mine:
        return x
    x = _new(x, edited=sorted({*x["edited"], *mine}))
    return _finish(x, "edited") if x["state"] in OPEN else x


def _finish(x: dict, why: str) -> dict:
    """The end: a conclusion only if it's strong; a hint, if there was something to compare; and nothing else."""
    was, res = x["state"], gains.compare(*x["sides"], prints=tuple(x["prints"]))
    strong = why == "concluded"
    said = {k: res[k] for k in ("state", "why", "confidence", "held", *gains.MEASURES) if k in res}
    # (with a place and too little played there, the reference's from before still say something, as a hint)
    if not strong and res["state"] in ("need_more", "incomparable") and x["before"]:
        old = gains.compare([_with_scene(r, None) for r in [*x["before"], *x["sides"][0]]][-gains.MOST:], [_with_scene(r, None) for r in x["sides"][1]], prints=tuple(x["prints"]))
        said = {k: old[k] for k in said.keys() | {"confidence", "held", *gains.MEASURES} if k in old} if old["state"] not in ("need_more", "incomparable") else said
    hint = None if strong or said["state"] in ("need_more", "incomparable") or why in ("another_version", "edited") else {**said, "confidence": "weak"}
    return {**x, "state": "ended", "paused": None, "end": {"why": why, "applied": was == "applied", "result": said if strong else None, "hint": hint}}


def outcome(x: dict, values: dict | None = None) -> dict:
    """What comes of it → {"holds_learning", "writes": always none, "conclusion", "hint", "offers": [what the player may accept]}.
    values: {key: value} in the file now. "back": {key: the last valid value}, for the keys that still have what the experiment put there;
    "left": the ones that don't, that are the player's or the game's now. "mine": keeping it as the player's own. "keep": what a strong conclusion found worth it."""
    out = {"holds_learning": holds_learning(x), "writes": [], "conclusion": None, "hint": None, "offers": []}
    end = x.get("end")
    if not end:
        return out
    out.update(conclusion=end["result"], hint=end["hint"])
    if not end["applied"] or values is None:
        return out
    exp, to = x["exp"], x["exp"]["to"]
    good = end["result"] and gains.after(exp, end["result"], x["reference"])["do"] == "keep"
    still = [k for k in exp["keys"] if k not in x["edited"] and k in values and gains.optimal._norm(values[k]) == gains.optimal._norm(to)]
    if good:
        out["offers"].append({"do": "keep", "values": {k: to for k in still}})
    elif still:
        out["offers"] += [{"do": "back", "values": {k: x["reference"][k] for k in still}, "left": [k for k in exp["keys"] if k not in still]},
                          {"do": "mine", "values": {k: to for k in still}}]
        out["at_goal"] = False  # till one of them is chosen, it's played with other graphics than the priority's: nothing's learned from it
    return out


def remember(notes: dict, x: dict) -> dict:
    """What's known of each setting, with this one's conclusion if it's strong. A hint goes nowhere near it: it doesn't put a candidate
    before another, nor takes one for seen."""
    end = x.get("end") or {}
    if not end.get("result"):
        return copy.deepcopy(notes or {})
    return gains.conclude(notes, x["exp"], {**end["result"], "ids": [[gains.id_of(r) for r in s] for s in x["sides"]], "sessions": [len(s) for s in x["sides"]]}, x["context"])


def read(d) -> dict | None:
    """What was noted, if it can be gone on with: another shape, or damaged, and it's as if there were none."""
    need = {"id": str, "exp": dict, "reference": dict, "prints": list, "context": list, "sides": list, "before": list, "counted": list, "thrown": list, "gone": (int, float), "edited": list}
    ok = isinstance(d, dict) and d.get("v") == V and d.get("state") in ("offered", *OPEN, "ended") and all(isinstance(d.get(k), t) for k, t in need.items()) and len(d["sides"]) == 2 \
        and len(d["prints"]) == 2 and isinstance(d["exp"].get("keys"), list) and set(d["exp"]["keys"]) <= set(d["reference"]) and (d["state"] != "ended") == (not d.get("end"))
    return copy.deepcopy(d) if ok else None
