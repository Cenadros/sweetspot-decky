# Block 06 · Where each learned value comes from

**Status: its first piece is built, a pure module (`advisor/origin.py`). Nothing in the plugin calls it: `main.py`, what's kept, the panel and today's learning are as they were. It's been tried on a
bench over the plugin's real learning ([below](#on-the-bench)).** The rest of this is a design. Decided: what had been learned before isn't accredited, and watching goes on abstaining with it ([WATCHING](WATCHING.md)). Nothing is
migrated, and nothing from before is given an origin.

## Why

An entry of `tune.json` has a `place`, that's where it was **played last**: `_learn_from` writes it in every session, whoever learned what's in it. So a limit brought from another console, or by an
older version, has this console's place after one session. An estimate (`inherited`) loses that word as soon as anything in it changes, and the rest of its values stay.

## Where it'd be noted

**In one place: `_update_tune`**, that every change in what an entry says goes through. It already has the entry as it was (`est`) and as it's left (`gt`), and writes it. What's the same keeps the origin it had, or
none. What's different was decided by this session **only in `step()` and `_check_session`**: being different isn't enough (`_withdraw_spend`, below), so whoever changes it has to say which values it learned.

`_change_hands` (`custody.put_away`, `bring_back`) doesn't go through it: it moves whole entries as a shortcut's id becomes another game's, and back. The origins go inside, untouched; as they're signed for the
game, one that ended up in another's says nothing. **The game isn't its id**: two that share a shortcut's id have the same one, so for a shortcut it's the program too (`_standing`).

| Who changes it, through `_update_tune` | What it changes | Its origin |
|---|---|---|
| `_learn_from`, `step()`: a step in the graphics | `gfx[key]` and those that go with it, `raised`, `no_raise`, `mirrors`, `spent` | the session, for each key that moves |
| The same: a step in the watts | `watts`, `lowered` (what's added), `floor`, `spent` | the session, for each value |
| `_check_session`: lowering didn't help | `gfx[key]` (back to what it was), `cpu_limited` | the session for `cpu_limited`; `gfx[key]` goes back to the origin its value had before, that `check` has to keep. If the entry had nothing of that setting before the step, undoing it is this session's decision too, and it's told as learned. The settings that go with it are given its value: one that had another before has none |
| `_withdraw_spend`, from `_reconsider` | puts back `unspent["was"]` | the ones they had: `was` has to keep them next to the values |
| `_withdraw_spend`, with an offer from before `unspent` was noted | sets `watts` to the limit it was being played at, or takes keys out of `gfx` and `raised` | **none** for that `watts`: it's what there was, and nobody learned it. What's taken out takes its origin along |
| Applying it or opening the panel (`gt.pop("new")`) | nothing that's learned | as they were |
| An update of the game, in `step()` | forgets `floor`, `no_raise`, `cpu_limited` | they go with them |

`checked`, `settled` and `settled_as` are conclusions, not values, and today's learning goes by them later (with `checked`, no other step is checked). They'd have one too, by the same session: without it, whoever
watches can't say what today's learning will do next. `votes` don't: each one says how it was played, and the watcher compares them with its own.

**Never given one**

- What `_tune_inherit` works out (`context`, `before`, `fps`), nor what `_before_margin` or `_scale_watts` make of another value: it's an estimate, though it came from a value that had its origin. When a session
  changes one value of an estimated entry, only that one gets it.
- What was there when this is installed, in any format: `goal@fps`, `goal@=…`, with `place` or without. No origin means unknown, for good, till a session decides that value again.
- What the player sets (`overrides`) isn't learned, and isn't in here.

## What it is (`origin.py`)

Next to the values, in the same entry, `origin`:

| Values | Their origins |
|---|---|
| one: `watts`, `floor`, `spent`, `cpu_limited`, `checked`, `settled`, `settled_as` | `{field: o}` |
| one for each setting: `gfx`, `mirrors` | `{field: {key: o}}` |
| in a row: `lowered`, `raised`, `no_raise` | `{field: [o or null, one for each, in the same order]}`. Not by its value, as was first thought: the same one may be there twice, learned here and not |

Each `o`: `sid`, the session's own name (`id.sid`), random; and `of`, a seal of the field, the key, the value, the way of playing (the entry's name), the game and that `sid`: with this installation's mark on
`generic`, with the console's model on a known one (`identity.signed`).

| | |
|---|---|
| `who(game, way, device, mark)` | whose a value is. Given each time and never kept |
| `decided(was, now, learned, who, sid, back)` | the entry with its origins, after a change. `learned`: what the session decided, said by whoever decides it. `back`: what was kept to go back to |
| `kept(part, entry)` | some of an entry's values with the origins they have, for `check` and `unspent["was"]` |
| `known(entry, who)`, `accredited(entry, who)` | for each value, whether it was learned here; and whether all of them were |
| `bare(entry)` | an entry with none of it, for what's shown, logged or taken out |

- **What isn't said to be learned isn't**, though it's different. What's the same as it was keeps the origin it had. What's put back has the one it was kept with. All the rest has none.
- **It signs the value too.** An older SweetSpot writes values and leaves `origin` as it was: if the value isn't the one that was signed, it's unknown. If it leaves the very one that was signed, it's known: it was
  learned here, whoever wrote it last.
- **By the field, the key, the way of playing and the game**, so one copied to another place, entry or game doesn't stand.
- **What's undone is as it was before the step**, also when the step had decided again the very value there was: the origin the step gave it goes with it. But what's the same and isn't known now stays
  unknown, though it was kept with an origin: as when the step was taken with no mark.
- **In a row**, one added or taken out by who doesn't write origins leaves the whole row unknown, and so does any other order. (But for a full row of equal values, that's the same after one more: it can't be
  told from nothing having happened.) Of two that are the same, which one is left can't be told: unless all of them were
  learned here, it's unknown.
- **An estimate has none while it's one** (`inherited`, `estimated`), and when a session changes a value of it, only that one gets it.
- **Nothing's thrown away for not being this one's**: with another mark, or with none for a while, the origins of what isn't touched stay as they were, and with the mark back they stand again. (But for two that are
  the same in a row, when one's cut.) What's decided meanwhile, though it's the same value, has none.
- With no mark that can be read on `generic`, no game, no way or no `sid`: no origin. The value is learned all the same, as today, and nobody will know later either.
- **The mark is never in it**, nor the game, the console or the value; and neither the seal nor `sid` are to go to the panel, the log or what's exported (`bare`).
- Two known consoles of the same model aren't told apart, as everywhere else.

## On the bench

`tests/origin_bench.py` follows the real backend through made-up sessions (they open, they're measured, they close, and today's learning decides). Each time `main.py` changes an entry, it looks at what it had, what it
left and what it answered, and notes the origins apart, never in the file. `tests/test_origin_real.py` checks them against what was really decided: graphics and watts, down, up, undone and withdrawn; `lowered` cut at
eight; an update; what was learned before, in each shape; estimates of another charger and of another FPS target; a console nobody knows, with its mark, without it and with another; a shortcut that opens another
game and goes back; and made-up lives.

- **A new value has the session that decided it**. With one installation, followed from the start and each session seen whole, nothing's left without but for the first row of the table. What's put back or cut keeps the one it had.
- **What was there before, and estimates, are never known**, nor is a value that's taken from them: the limit it goes back to, the setting whose raise is undone, or a floor nobody knows it stops at. One that's worked
  out from what was played here is, though the rest of the entry isn't.
- **Nothing's different for being followed**: what's learned, the history, the panel, the log and what Optimize writes. No seal, nor any session's name, gets to the panel, the log or `tune.json`.

**What was decided is told by what `main.py` answered**, not by what's different. All that's different and nobody said, or that's decided with something that isn't known to be of here, has no origin, and the bench
lists it with why:

| It can't be told | What's missing |
|---|---|
| The settings that go with one that's lowered, once the first step was checked (with `checked`). The step moves them, and neither its answer nor the entry names them: `check` does the first time, `mirrors` when it was raised | `step()` saying the keys it moved, all of them |
| **What it was decided with.** The session that decides is known, but it goes by two votes (three to settle), and the entry doesn't say whose the others are: they may be of another installation, of an older version, or of a session that wasn't seen whole. The same with the sessions a step is checked with (`check["after"]`) | the session of each vote and of each look, signed as a value is. The bench notes them apart |
| That it settled, and that the first step did help: it's answered with nothing, as when nothing's decided. The bench takes them from the entry, for only that sets them | `step()` saying them too |
| A session that was already open as the plugin loaded, or one of the parts of a launch: what it decides is nobody's | nothing: that's how it should be. But the first part doesn't know that it'll be cut: what it had decided, and what's taken from it later, stops being known once the second one is in the history. With the history gone, nobody would tell |

**Known, and yet something from before had a say**: not in the value, but in what was chosen. A setting that isn't raised for an old `no_raise`, a step that isn't checked for an old `checked`, whether the watts or the
graphics go back first for an old `spent`, or that a note's given instead of a step for an old `cpu_limited`. The same with a step taken from an old value: it was played here as it was, and it's one step from it.
Whoever needs all of it to be of here has to ask for the whole entry (`accredited`), that says no while any of that is in it.

## Who'd read it

Only `observed.learned_here`, instead of the watcher's own `origins`: every learned value it's given has to have its origin. One that hasn't, and it abstains, as now. **Today's learning would go on without
looking at it**: it decides the same.

## What it needs before it's connected

- `check` and `unspent["was"]` kept with `kept`, and given back to `decided`. `check` only has `before` today: it'd need its values as an entry has them (`gfx`, with the setting and the ones that go with it), and `bare`
  to take that out too.
- `decided` called once the entry no longer says it's an estimate, or nothing of it would get one.
- What filters `lowered` and `raised` before a step (`_sound`, `_no_generated`) going through it as well: if not, the row no longer goes with its origins and is unknown from then on.
- `_tune_get`, that the panel is given whole, going through `bare`.
- `votes` and `check["after"]` saying whose each one is, or what's decided with them can't be said to be of here ([above](#on-the-bench)); and whoever counts them asking whether each session proves anything (`identity.proving`), not only whether it
  seemed whole.
- A value that's taken from the entry, as the limit it goes back to, told only if the one it's taken from is known.
- A `check` that was already under way, with nothing kept to go back to: what it leaves isn't known.
- `_update_tune` told which session it is and which values were learned, the settings that go along too: today it only gets a function. Without that (the panel, `_withdraw_spend`), nothing new gets an origin.
- Room: some 60 bytes for each value.
- A new word in an entry has to be told to be learned or not: a test looks for them in `main.py`.
- The bench's tests with it in its place, instead of beside it: the same is learned, shown and written. The module's own (`tests/test_origin.py`) go over each row of the table, estimates changed
  in part, each older shape, an older version that writes in between, two installations with one file, a shortcut that changes hands, and made-up lives where nothing's ever known that wasn't learned.
