"""What's learned, as it leaves the plugin (plan block 06, docs/design/b06/EXITS.md). Pure. An entry of tune.json may hold whose each thing in it is: that's the plugin's own, for deciding what
to believe, and it isn't for the panel, a log nor whatever is handed to somebody. It's taken out here, and what's kept has it whole: on the way out, and as what's learned is read (noted.py)."""
import copy

INTERNAL = ("origin", "support")  # whose each value is (origin.py), and whose each vote and look at a step is
OF_A_CHECK = ("fresh",)  # and only in a step that's being checked: which of its settings the entry said nothing of before, noted by the session that started it


def tune(entry) -> dict:
    """An entry of tune.json without that → another one. By where it goes, and not by its name wherever it is: in the entry, in what it keeps of a step being checked, and in what there was before an
    offer. A game may have settings called just the same, and those are its own (gfx, mirrors, and the lists of what was raised)."""
    out = {k: copy.deepcopy(v) for k, v in entry.items() if k not in INTERNAL} if isinstance(entry, dict) else {}
    for part in (out.get("check"), out.get("unspent"), out["unspent"].get("was") if isinstance(out.get("unspent"), dict) else None):
        if isinstance(part, dict):
            for k in INTERNAL:
                part.pop(k, None)
    if isinstance(out.get("check"), dict):
        for k in OF_A_CHECK:
            out["check"].pop(k, None)
    return out
