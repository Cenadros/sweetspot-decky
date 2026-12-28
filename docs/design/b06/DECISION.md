# Block 06 · What a session decided, said by who decides it

**Status: built, and nothing in the plugin asks.** Today's learning (`main.py`, `step()` inside `_learn_from`, and `_check_session`) decides, writes and answers as it did. Whoever wants to know where each learned value comes from
([ORIGIN](ORIGIN.md)) had to work it out from what changed, from the name of a function or from an empty answer. Now it can ask.

`_learn_from(appid, rec, gone, said)`: `said`, a dict of whoever asks, is filled in as it's decided. With none, that's how the plugin calls it, nothing's noted. They're copies, plain JSON. It isn't kept, shown nor
logged, and says nothing of who the session is, the console nor the installation. It stays empty if the session taught nothing (docked half way, gone, or the file couldn't be read).

| | |
|---|---|
| `kind` | `gfx`, `power`, `settled`, `cause_pending` or `cant_reach`, as `learn.decide` says it; `checked` or `undo`, what a check came to; or none: it decided nothing |
| `decided` | what it learned, one by one, as `origin.decided` takes it: `["watts"]`, `["gfx", key]`, `["lowered", value]`, `["raised", key]`… What a check puts back isn't in it: it's in `moved`. It gives them all the value the first one had, so it's only a return for the ones whose `was`, when the check `started`, is that one (whoever asks keeps it): for any other it's one the entry never had for it |
| `moved` | the settings it moved, first the one it's about and then **the ones that go along**: `key`; `held` and `was`, whether the entry said something of it and what; `played`, what Optimize wrote; and `to` |
| `watts` | how many watts it decided, if that's what it decided (`power`): the ones it leaves in the entry. None in any other |
| `taken` | what the value comes from, if it's one the entry had: `["lowered", watts]` or `["raised", key]` as something's undone, `["floor", watts]` if it's down to the floor the entry had, also when the step would get just there by itself |
| `voted` | whether the session counts as one more vote. (A full list of votes all alike looks the same with one more) |
| `votes` | the ones it went by, the last first: `ago`, how many votes ago (0 is this session's), and the `vote`. Two to change something, three to settle |
| `check` | of a step that's being checked: `event` (`started`, `looked`, `passed`, `failed`), `key`, `also`, `before`, `base`, `after`, and `used`, which looks it went by, by how many ago |
| `dropped` | a check that was let go without ending: `version`, `target` or `changed` (what's compared isn't the step alone: [GROUPS](GROUPS.md)) |
| `unsettled` | it had settled, and it no longer holds, or was for another way of playing |
| `forgot` | what the entry had and an update of the game takes out: `settled`, `cpu_limited`, `checked`, `note`, `floor`, `no_raise`. The votes there were go too |
| `estimate` | the entry was worked out from another (`inherited`): what `was` says is the estimate's |

- **It says what was decided, not whether it's to be believed**: whose the votes and the looks are, and whether what's `taken` is known, is for whoever asks to tell.
- **What was decided is in the entry only if it was written**: `_update_tune` answers nothing if the file couldn't be read, and it may fail as it writes.
- With `cant_reach`, `cause_pending`, or a step that turned out not to move anything, the votes are gone and nothing's learned: `decided` is empty and `votes` says which they were.
- `_withdraw_spend`, that takes back an offer nobody applied, isn't a decision of this session: it puts back what `unspent` kept, and it isn't told here.

## Tried

`tests/test_decision.py`: each kind of decision next to what the file says it did; made-up lives where all that changed is told and all that's told happened; the same lives asked and not asked, with what's learned, the history, the
panel, the notices, the files and the log the same; and that nothing in the plugin asks.

The origins' bench (`tests/origin_bench.py`, [ORIGIN](ORIGIN.md#on-the-bench)) goes by it now, and no longer by a function's name nor an empty answer. What it worked out before is still worked out, apart: the two have to
agree in each decision, what it was and whether it's known what it was decided with, or its tests fail. They do, abstentions included, but for one thing, that's only said: **the setting that goes along with one that's
lowered with no check of its own, if the entry doesn't name it**. Nobody did, it had no origin, and now it does. What's put side by side is `kind`, `decided`, `moved` (but for `played`), `votes`, `voted` (but with a full list that's as it was,
where nothing else tells it), `check`, and whether what it went by is known. `taken` is by what comes of it. The rest (`played`, `dropped`, `unsettled`, `forgot`, `estimate`) is only tried in
`tests/test_decision.py`, and so is which of the two it is when there's nothing to lower and nothing's noted.
