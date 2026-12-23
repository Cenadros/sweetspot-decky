"""Graphics to choose from for an FPS target (plan block 05, docs/design/b05). Pure. Nothing writes them yet.

Each candidate is a whole set of values the file takes, never a number worked out: what's there now, the priority's own, a lighter
priority's (a set already chosen to go together, with its own reference), and one step up of a single setting. Which one is a place to
start is said with its reason, and what nobody measured is told as an estimate."""
import re

from . import optimal, rendering

LIGHTER = {"calidad": ("equilibrado", "bateria"), "equilibrado": ("bateria",), "bateria": ()}
NEVER_UP = {"raytracing", "camera", "vsync", "textures"}  # textures: nobody knows how much memory is left


def _same(a, b) -> bool:
    x, y = optimal._num(a), optimal._num(b)
    return optimal._norm(a) == optimal._norm(b) or x is not None and x == y


def legal(value, now, scale: dict | None, options=None) -> bool:
    """A value this file takes for sure: the one it has, one its menu lists, or one on its known scale."""
    if _same(value, now) and not (scale and scale["kind"] == "toggle"):
        return True  # (a switch's "yes" and "true" say the same, and the file only takes its own)
    if options:
        return any(_same(value, o) for o in options)
    if not scale:
        return False
    if scale["kind"] == "scale":
        return any(_same(value, o) for o in scale["order"])
    if scale["kind"] == "toggle":
        pair = next((p for p in (("true", "false"), ("on", "off"), ("yes", "no"), ("enabled", "disabled")) if optimal._norm(now).lower() in p), None)
        return bool(pair) and optimal._norm(value).lower() in pair  # in the file's own words
    if scale["kind"] == "words":
        return optimal._word(value) is not None and optimal.WORD_RANK[optimal._word(value)] in (2, 3, 4)
    return False  # an upscaler's other modes: nothing says this game has them


_MEMORY = re.compile(r"vram|video_?mem|memory|pool|streaming|virtual_?tex", re.I)


def held(name: str, v, now, scale, text=None, text_now=None) -> bool:
    """A value a candidate never takes over the file's: anything that says of frame generation (its own switch, or an option that
    comes with it), and textures above what's there, or that can't be told not to be: nobody knows how much memory is left."""
    if rendering.about(name)[1] or rendering.picks(text, v) is not None or rendering.picks(text_now, now) is not None:
        return True
    own = name.rpartition("/")[2]
    if _same(v, now) or optimal.category(own) != "textures" and not _MEMORY.search(own):
        return False
    a, b = _rank(scale, v, own), _rank(scale, now, own)
    return a is None or b is None or a > b


def _rank(scale, v, name=""):
    """How much a value costs next to the others of its setting. An upscaler's mode by how much is drawn: its numbers go either way."""
    if not scale:
        return None
    texts = {optimal._norm(k): t for k, t in (scale.get("texts") or {}).items()}
    if rendering.is_upscaler(name):
        said = texts.get(optimal._norm(v), v)
        return 2 if rendering.is_off(said) else rendering.SHARE.get(rendering.mode(said))
    if scale["kind"] == "scale":
        return next((i for i, o in enumerate(scale["order"]) if _same(o, v)), None)
    if scale["kind"] == "words":
        w = optimal._word(v)
        return optimal.WORD_RANK[w] if w else None
    if scale["kind"] == "toggle":
        on = optimal._norm(v).lower() in ("true", "on", "yes", "enabled")
        return int(on != optimal.is_reversed(name))
    return None


def _text(texts, k, v):
    return {optimal._norm(o): t for o, t in ((texts or {}).get(k) or {}).items()}.get(optimal._norm(v))


def build(goal: str, sets: dict, now: dict, scales: dict, names: dict, options: dict | None = None, hidden=(), mirrors: dict | None = None,
          texts: dict | None = None, paths: dict | None = None) -> list:
    """→ [{"id": "now" | "own" | "lighter:<goal>" | "richer", "values": {key: value}, "left": [[key, why]],
    "whole": it's a priority's set as it is, nothing kept back nor left out, "also": the names of others that come out the same}].
    sets: {goal: {key: value}}, what each priority writes. names: {key: the setting's name}. options: {key: [values its menu has]}.
    paths: {key: its name with its section, "Section/Name"}. texts: {key: {value: what its menu calls it}}. hidden: keys its menu doesn't show: never touched. mirrors: {key: [the keys that say the same thing]}: they move together."""
    options, mirrors, out = options or {}, mirrors or {}, []
    pairs = [[k, *v] for k, v in mirrors.items()]
    pair_of, scales = {x: g for g in pairs for x in g}, dict(scales)
    for g in pairs:  # the same setting in two places: what's known of one is known of the other
        known = next((scales[x] for x in g if scales.get(x)), None)
        scales.update({x: known for x in g if known and not scales.get(x)})

    def add(name, want, set_=None):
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
        for group in pairs:  # half of a pair is a file that says two things
            if any(x in values for x in group) and any(x in [y for y, _ in left] for x in group if x in want):
                for x in group:
                    if values.pop(x, None) is not None:
                        left.append([x, "with_its_pair"])
        full = {**{k: v for k, v in now.items() if v is not None}, **values}
        whole = set_ is not None and not left and set(values) == set(set_) and all(_same(values[k], set_[k]) for k in set_)
        twin = next((c for c in out if all(_same(full[k], c["full"][k]) for k in full)), None)
        if twin:
            twin["also"].append(name)
        else:
            out.append({"id": name, "values": values, "left": left, "full": full, "whole": whole, "also": []})
    add("now", {})
    own = sets.get(goal) or {}
    if own:
        add("own", own, own)
    for g in LIGHTER[goal]:
        if not sets.get(g):
            continue
        # nothing in it goes up from what there would be without it (the priority's own, or what the file has)
        want = {}
        for k, v in sets[g].items():
            was = own.get(k, now.get(k))
            a, b = _rank(scales.get(k), v, names.get(k, k)), _rank(scales.get(k), was, names.get(k, k))
            want[k] = v if was is None or _same(v, was) or a is not None and b is not None and a <= b else was
        # nor, over what the file has, textures nor anything of frame generation: not from the lighter set nor from the priority's own
        want = {**own, **want}
        stay = {k for k, v in want.items() if now.get(k) is not None and held(
            (paths or {}).get(k) or names.get(k, k), v, now[k], scales.get(k), _text(texts, k, v), _text(texts, k, now[k]))}
        want.update({x: now[x] for k in stay for x in pair_of.get(k, [k]) if now.get(x) is not None})  # (in both places, if it has two)
        add(f"lighter:{g}", want, sets[g])
    base = {**now, **own}
    ordered = sorted((k for k in base if optimal.category(names.get(k, k)) not in (None, *NEVER_UP)),
                     key=lambda k: -optimal.COST_ORDER.index(optimal.category(names.get(k, k))))
    for k in ordered:  # the cheapest kind of setting first, and one only
        sc = scales.get(k)
        if k in hidden or not sc or sc.get("cap") or sc["kind"] == "toggle":
            continue
        up = optimal.shift(sc, base[k], 1)
        if up is not None and not _same(up, base[k]) and _rank(sc, up) is not None and _rank(sc, up) > (_rank(sc, base[k]) or 0):
            add("richer", {**own, **{x: up for x in pair_of.get(k, [k]) if x in now}})
            break
    for c in out:
        del c["full"]
    return out


def measured_lighter(goal: str, fps: int, refs: dict) -> str | None:
    """The lighter priority of this same game measured on this very device at this very FPS target, when the priority's own graphics
    are only known to give fewer: the least light of them. refs: {goal: firstguess.reference} of this device."""
    own = refs.get(goal)
    if not own or not own["fps"] or fps <= own["fps"]:
        return None
    return next((g for g in LIGHTER[goal] if (r := refs.get(g)) and r["measured"] and r["fps"] == fps), None)


def lighter_set(goal: str, g: str, sets: dict, now: dict, scales: dict, names: dict, options=None, hidden=(), mirrors=None, texts=None, paths=None) -> dict | None:
    """The lighter priority's set as it would be written: {"values", "whole"}. None: part of it can't be, so it isn't that set."""
    if not sets.get(g):
        return None
    alone = build(goal, {goal: sets.get(goal) or {}, g: sets[g]}, now, scales, names, options, hidden, mirrors, texts, paths)
    c = next((c for c in alone if f"lighter:{g}" in (c["id"], *c["also"])), None)
    pair = {x: [k, *v] for k, v in (mirrors or {}).items() for x in [k, *v]}
    if c is None or c["left"] or not all(k in now and now[k] is not None and k not in hidden and legal(
            v, now[k], next((scales[x] for x in [k, *pair.get(k, [])] if scales.get(x)), None), (options or {}).get(k)) for k, v in sets[g].items()):
        return None
    full = {**{k: v for k, v in now.items() if v is not None}, **c["values"]}
    return {"values": {k: full[k] for k in dict.fromkeys([*sets[g], *(sets.get(goal) or {})]) if k in full},
            "whole": all(_same(full[k], v) for k, v in sets[g].items()) and set(sets.get(goal) or {}) <= set(sets[g])}


def choose(goal: str, fps: int, refs: dict, made: list, used: bool = False, fg: str | None = None) -> dict:
    """Where to start for an FPS target → {"id", "why", "sure": "measured" | "documented" | "estimate", "at": its reference's FPS and
    watts | None}. used: this way of playing is already in use: it isn't changed, what sessions teach does that. fg: frame generation (rendering.frames): with it on, or
    not known, nothing measured without it says how it goes."""
    ids = {n: c for c in made for n in (c["id"], *c["also"])}
    start, ref = "own" if "own" in ids else "now", refs.get(goal)

    def at(g):
        return {"fps": refs[g]["fps"], "watts": refs[g]["watts"]} if refs.get(g) else None
    if start == "now":
        return {"id": start, "why": "nothing_known", "sure": "estimate", "at": None}
    if used:
        return {"id": start, "why": "in_use", "sure": "estimate", "at": at(goal)}
    if not ref:  # nobody said what FPS these graphics give here: no reason to lower them, nor to promise anything
        return {"id": start, "why": "no_reference", "sure": "estimate", "at": None}
    if fps == ref["fps"]:
        exact = ids["own"]["whole"] and fg in (None, "off")
        return {"id": start, "why": "its_reference", "sure": "estimate" if not exact else "measured" if ref["measured"] else "documented", "at": at(goal)}
    if fps < ref["fps"]:
        # more image is only a hypothesis till there's measured room (block 06); fewer watts come from the FPS themselves
        return {"id": start, "why": "fewer_fps_fewer_watts" if goal == "bateria" else "room_not_measured", "sure": "estimate", "at": at(goal)}
    g = measured_lighter(goal, fps, refs)
    c = ids.get(f"lighter:{g}") if g else None
    if c and not c["left"]:
        return {"id": f"lighter:{g}", "why": "measured_there", "sure": "measured" if c["whole"] and fg in (None, "off") else "estimate", "at": at(g)}
    return {"id": start, "why": "no_measured_lighter" if not g else "not_reproducible", "sure": "estimate", "at": at(goal)}
