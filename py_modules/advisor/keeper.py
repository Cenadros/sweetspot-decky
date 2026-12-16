"""Making sure the game keeps the graphics SweetSpot wrote.

Pure helpers: callers pass in how to read a value and how to compare two, so everything here can be tested
without a game. See docs/USER_JOURNEY.md, "Graphics: making sure the game uses them".

- compare(): every written setting against the file, by meaning.
- classify(): who changed each setting that differs, by timing:
    "outside": already different before the game started (Steam Cloud, another tool, a backup restored by hand);
    "game":    changed within GAME_WINDOW_S of launch, too early for a menu visit (start-up reset, auto-detection);
    "menu":    changed later, most likely by the player in the game's menu.
- confidence(): how much SweetSpot knows about a game's settings ("checked", "learned", "estimated").
- remember_seen(): passive learning of the values each setting takes, to know its range.
"""

GAME_WINDOW_S = 30  # a change this soon after launch is the game's own doing
SEEN_MAX = 12  # distinct values remembered per setting


def compare(changes: list, read, same) -> list:
    """One row per written setting: {key, file, label, applied, now, kept}.
    read(change) -> current value or None (missing); same(a, b) -> bool."""
    rows = []
    for c in changes:
        try:
            now = read(c)
        except Exception:
            now = None
        rows.append({"key": c["key"], "file": c["file"], "label": c.get("label") or c["key"],
                     "applied": c["value"], "now": now, "kept": now is not None and same(now, c["value"])})
    return rows


def classify(rows: list, first_seen: dict, t0, window: float = GAME_WINDOW_S) -> dict:
    """Split the rows that differ by who most likely changed them.
    first_seen: {key: epoch when first seen different, or "pre" if different before launch}.
    t0: session start (epoch), or None if unknown (plugin restarted mid-game): then everything is "menu"."""
    out = {"kept": [], "outside": [], "game": [], "menu": []}
    for r in rows:
        if r["kept"]:
            out["kept"].append(r)
            continue
        seen = first_seen.get(r["key"])
        if seen == "pre":
            out["outside"].append(r)
        elif t0 is not None and seen is not None and seen - t0 <= window:
            out["game"].append(r)
        else:
            out["menu"].append(r)
    return out


def confidence(profile: dict | None, preset: str | None = None) -> str:
    """checked: the profile was checked against the game's menu on a handheld (profile["checked"]);
    learned: the preset was captured from the player's own menu settings;
    estimated: everything else (research, engine defaults, automatic)."""
    if not profile:
        return "estimated"
    if profile.get("checked"):
        return "checked"
    pr = ((profile.get("presets") or {}).get(preset) or {}) if preset else {}
    if pr.get("captured_at"):
        return "learned"
    return "estimated"


def remember_seen(seen: dict, values: dict) -> bool:
    """Add the current values to {key: [distinct values]}. True if anything new was learned."""
    new = False
    for k, v in values.items():
        if v is None:
            continue
        lst = seen.setdefault(k, [])
        sv = str(v).strip().strip('"')
        if sv not in lst:
            lst.append(sv)
            del lst[:-SEEN_MAX]
            new = True
    return new


def known_range(seen: dict, key: str):
    """(lowest, highest) of the numeric values seen for a key, if at least two distinct ones were seen."""
    nums = []
    for v in seen.get(key) or []:
        s = str(v).lower()
        if s.startswith("dword:"):
            try:
                nums.append(int(s[6:], 16))
            except ValueError:
                pass
            continue
        try:
            nums.append(float(s))
        except ValueError:
            pass
    nums = sorted(set(nums))
    return (nums[0], nums[-1]) if len(nums) >= 2 else None
