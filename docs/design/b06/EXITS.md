# Block 06 · What leaves the plugin, and what doesn't

**Status: built, and there's nothing to take out yet.** Nobody keeps whose each learned value is ([ORIGIN](ORIGIN.md)), nor of which session each vote and each look is. Before anybody does, this is what stops it from leaving: an entry of
`tune.json` will hold sessions' names and seals, that are the plugin's own, for deciding what to believe.

`outward.tune(entry)`: an entry without them, another one. **By where they go, not by their name wherever it is**: `origin` and `support` in the entry, in its `check`, in its `unspent` and in `unspent["was"]`; and
`fresh` in its `check`, and nowhere else: which settings of the step the entry said nothing of before, each noted by the session that started it (`transition.py`, #121). A game may have settings called
`origin`, `support` or `fresh`: in `gfx`, `mirrors`, `raised`, `no_raise`, `new`, `check["key"]` or a note, they're its own, and they stay.

**What's kept has it whole.** What's read of it to recommend or to make an estimate has none already ([NOTES](NOTES.md)): this is the second of two, and it's enough by itself. The entry that's changed is worked on as it's kept.

## The ways out

| | What it has of what's learned | |
|---|---|---|
| `get_game`, `tune` | **the whole entry**, for each priority, or an estimate, that may bring all there is in `unspent["was"]` of an older one | goes through `outward.tune` |
| `get_optimal`, `tune` | `note`, `settled` and the watts, one by one | nothing to take out |
| The profile, the graphics' tables, the editor, what Optimize would write, the state of each game, the list | values | nothing to take out |
| `game_state`, `set_panel_state` | they look at `new` and the watts, and answer something else | nothing to take out |
| Events (`notice`, `status`, `started`…) | the change that's told, that `step()` puts together by itself | nothing to take out |
| The log | the same change, and a session's record as it's measured, with no name yet | nothing to take out |
| Sessions (`get_sessions`, `energy_evidence`, the live one) | who each session is was already left out (`identity.bare`) | as it was |
| The diagnosis (`diagnostics.py`) | counts, by its own lists. It's shown to the player, who may copy it to the clipboard (docs/design/b08/DIAGNOSTICS.md) | nothing to take out |
| The research's request | the settings of the file, not what's learned | nothing to take out |
| Files | `tune.json`, a shortcut's that's put away (`custody`), one that was damaged and set aside, and the copy of the settings that's made before a migration (`datastore`): that's where it's kept, whole, and none of them leaves the console. The copy leaves this installation's mark out, and it'd have the seals | not a way out |

There's no other export. **A new one has to be looked at**: `tests/test_outward.py` has the list of all that the frontend may call, and of who reads what's learned in `main.py`, and it fails with one that isn't in it.

## Tried

On made-up games, with marks in every place they may go: every call the frontend may make but four, that would open a game, read its FPS or move a limit, and answer with a yes, a no or an error; some have nothing to do there, and answer just that.
The ones that say more with the game open, with it open; the events, and the log while it's learned from. No mark in any;
the panel gets just what it'd get with nothing marked, for each priority, on battery and on its charger, and as an estimate; `tune.json` isn't touched by asking; and the same sessions decide, tell and write the same with marks and without them.

## What it depends on

- **Whose the votes and the looks are** (`support.py`, #117) goes under `support`. With its real notes and `origin.py`'s, put where they'd be kept as games are learned, nothing leaves and it's learned the same (`tests/test_notes_out.py`),
  `get_sessions` once a game has been updated included; and so with the ones that `transition.py` gives of all of it together, `check["fresh"]` among them.
- **They go by where they are, never by their name**: one that took them out by name, however deep, would take a game's own setting called `support` with them from `mirrors`. `outward.tune` is the one for an entry.
- Keeping them is another step, and it has to look at what this one doesn't touch: `_withdraw_spend` puts `unspent["was"]` back over the entry that's changed, with whatever it has. (`_tune_inherit` no longer brings any: it's given the others by what they say alone.)
