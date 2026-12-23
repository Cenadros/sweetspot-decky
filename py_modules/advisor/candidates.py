"""Graphics to choose from for an FPS target (plan block 05, docs/design/b05). Pure. Nothing writes them yet.

Each candidate is a whole set of values the file takes, never a number worked out: what's there now, the priority's own, a lighter
priority's (a set already chosen to go together, with its own reference), and one step up of a single setting. Which one is a place to
start is said with its reason, and what nobody measured is told as an estimate."""
from . import optimal, rendering

LIGHTER = {"calidad": ("equilibrado", "bateria"), "equilibrado": ("bateria",), "bateria": ()}
NEVER_UP = {"raytracing", "camera", "vsync", "textures"}  # textures: nobody knows how much memory is left


def _same(a, b) -> bool:
    x, y = optimal._num(a), optimal._num(b)
    return optimal._norm(a) == optimal._norm(b) or x is not None and x == y


def legal(value, now, scale: dict | None, options=None) -> bool:
    """A value this file takes for sure: the one it has, one its menu lists, or one on its known scale."""
    if _same(value, now):
        return True
    if options:
        return any(_same(value, o) for o in options)
    if not scale:
        return False
    if scale["kind"] == "scale":
        return any(_same(value, o) for o in scale["order"])
    if scale["kind"] == "toggle":
        return isinstance(value, bool) or optimal._norm(value).lower() in ("true", "false", "on", "off", "yes", "no", "enabled", "disabled")
    if scale["kind"] == "words":
        return optimal._word(value) is not None and optimal.WORD_RANK[optimal._word(value)] in (2, 3, 4)
    return scale["kind"] == "upscaler" and optimal._norm(value).lower().replace(" ", "") in optimal.UPSCALER_MODES


def _rank(scale, v):
    """How much a value costs next to the others of its setting. An upscaler's mode by how much is drawn: its numbers go either way."""
    if not scale:
        return None
    texts = {optimal._norm(k): t for k, t in (scale.get("texts") or {}).items()}
    if scale["kind"] == "upscaler" or any(rendering.mode(t) for t in texts.values()):
        said = texts.get(optimal._norm(v), v)
        return 2 if rendering.is_off(said) else rendering.SHARE.get(rendering.mode(said))
    if scale["kind"] == "scale":
        return next((i for i, o in enumerate(scale["order"]) if _same(o, v)), None)
    if scale["kind"] == "words":
        w = optimal._word(v)
        return optimal.WORD_RANK[w] if w else None
    return None


def build(goal: str, sets: dict, now: dict, scales: dict, names: dict, options: dict | None = None, hidden=(), mirrors: dict | None = None) -> list:
    """→ [{"id": "now" | "own" | "lighter:<goal>" | "richer", "values": {key: value}, "left": [[key, why]]}], without repeating
    one that's the same as another.
    sets: {goal: {key: value}}, what each priority writes. names: {key: the setting's name}. options: {key: [values its menu has]}.
    hidden: keys its menu doesn't show: never touched. mirrors: {key: [the keys that say the same thing]}: they move together."""
    options, mirrors, out = options or {}, mirrors or {}, []
    pairs = {k: [k, *v] for k, v in mirrors.items()}

    def add(name, want):
        values, left = {}, []
        for k, v in want.items():
            if k in hidden:
                left.append([k, "hidden"])
            elif k not in now or now[k] is None:
                left.append([k, "not_there"])
            elif not legal(v, now[k], scales.get(k), options.get(k)):
                left.append([k, "not_known"])
            else:
                values[k] = v
        for k, group in pairs.items():  # half of a pair is a file that says two things
            if any(x in values for x in group) and any(x in [y for y, _ in left] for x in group if x in want):
                for x in group:
                    if values.pop(x, None) is not None:
                        left.append([x, "with_its_pair"])
        full = {**{k: v for k, v in now.items() if v is not None}, **values}
        if not any(all(_same(full[k], c["full"][k]) for k in full) for c in out):
            out.append({"id": name, "values": values, "left": left, "full": full})
    add("now", {})
    own = sets.get(goal) or {}
    if own:
        add("own", own)
    for g in LIGHTER[goal]:
        if not sets.get(g):
            continue
        # nothing in it goes up from the priority's own: lighter in everything it changes
        want = {k: own.get(k, v) if (a := _rank(scales.get(k), v)) is not None and (b := _rank(scales.get(k), own.get(k))) is not None and a > b else v
                for k, v in sets[g].items()}
        add(f"lighter:{g}", {**own, **want})
    base = {**now, **own}
    ordered = sorted((k for k in base if optimal.category(names.get(k, k)) not in (None, *NEVER_UP)),
                     key=lambda k: -optimal.COST_ORDER.index(optimal.category(names.get(k, k))))
    for k in ordered:  # the cheapest kind of setting first, and one only
        sc = scales.get(k)
        if k in hidden or not sc or sc.get("cap") or sc["kind"] == "toggle":
            continue
        up = optimal.shift(sc, base[k], 1)
        if up is not None and not _same(up, base[k]) and _rank(sc, up) is not None and _rank(sc, up) > (_rank(sc, base[k]) or 0):
            add("richer", {**own, **{x: up for x in (k, *mirrors.get(k, ())) if x in now}})
            break
    for c in out:
        del c["full"]
    return out


def choose(goal: str, fps: int, refs: dict, made: list, played: bool = False) -> dict:
    """Where to start for an FPS target → {"id", "why", "sure": "measured" | "documented" | "estimate", "at": the FPS and watts of the
    set's own reference | None}.
    refs: {goal: firstguess.reference} of this very device, only the ones that count. played: this way of playing is already in use:
    it isn't changed, what sessions teach does that."""
    ids = [c["id"] for c in made]
    start = "own" if "own" in ids else "now"

    def at(g):
        r = refs.get(g)
        return {"fps": r["fps"], "watts": r["watts"]} if r else None

    def sure(g, exact):
        r = refs.get(g)
        return "estimate" if not r or not exact else "measured" if r["measured"] else "documented"
    ref = refs.get(goal)
    if start == "now" or played:
        return {"id": start, "why": "in_use" if played else "nothing_known", "sure": "estimate", "at": at(goal) if start == "own" else None}
    if not ref:
        # nobody said what FPS these graphics give here: no reason to lower them, nor to promise anything
        return {"id": start, "why": "no_reference", "sure": "estimate", "at": None}
    if fps == ref["fps"]:
        return {"id": start, "why": "its_reference", "sure": sure(goal, True), "at": at(goal)}
    if fps < ref["fps"]:
        # more image is only a hypothesis till there's measured room (block 06); fewer watts come from the FPS themselves
        return {"id": start, "why": "fewer_fps_fewer_watts" if goal == "bateria" else "room_not_measured", "sure": "estimate", "at": at(goal)}
    ready = [g for g in LIGHTER[goal] if f"lighter:{g}" in ids and refs.get(g)]
    for g in ready:  # the least that gets there
        if refs[g]["fps"] >= fps:
            return {"id": f"lighter:{g}", "why": "reaches_it", "sure": sure(g, refs[g]["fps"] == fps), "at": at(g)}
    last = refs[ready[-1]] if ready else None
    if last and (last["fps"] > ref["fps"] or last["fps"] == ref["fps"] and last["watts"] < ref["watts"]):
        return {"id": f"lighter:{ready[-1]}", "why": "closest_known", "sure": "estimate", "at": at(ready[-1])}
    return {"id": start, "why": "no_lighter_known", "sure": "estimate", "at": at(goal)}
