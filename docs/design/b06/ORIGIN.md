# Block 06 · Where each learned value comes from: design

**Status: a design, for a PR of its own. Nothing here is built.** Decided: what had been learned before isn't accredited, and watching goes on abstaining with it ([WATCHING](WATCHING.md)). Nothing is
migrated, and nothing from before is given an origin.

## Why

An entry of `tune.json` has a `place`, that's where it was **played last**: `_learn_from` writes it in every session, whoever learned what's in it. So a limit brought from another console, or by an
older version, has this console's place after one session. An estimate (`inherited`) loses that word as soon as anything in it changes, and the rest of its values stay.

## Where it'd be noted

**In one place: `_update_tune`**, that every change of what's learned goes through. It already has the entry as it was (`est`) and as it's left (`gt`), and writes it. What's different between them was
decided by this session; what's the same keeps the origin it had, or none.

| Who changes it, through `_update_tune` | What it changes | Its origin |
|---|---|---|
| `_learn_from`, `step()`: a step in the graphics | `gfx[key]` and those that go with it, `raised`, `no_raise`, `mirrors`, `spent` | the session, for each key that moves |
| The same: a step in the watts | `watts`, `lowered` (what's added), `floor`, `spent` | the session, for each value |
| `_check_session`: lowering didn't help | `gfx[key]` (back to what it was), `cpu_limited` | the session for `cpu_limited`; `gfx[key]` goes back to the origin its value had before, that `check` has to keep |
| `_withdraw_spend`, from `_reconsider` | puts back `unspent["was"]` | the ones they had: `was` has to keep them next to the values |
| Applying it or opening the panel (`gt.pop("new")`) | nothing that's learned | as they were |
| An update of the game, in `step()` | forgets `floor`, `no_raise`, `cpu_limited` | they go with them |

**Never given one**

- What `_tune_inherit` works out (`context`, `before`, `fps`), nor what `_before_margin` or `_scale_watts` make of another value: it's an estimate, though it came from a value that had its origin. When a session
  changes one value of an estimated entry, only that one gets it.
- What was there when this is installed, in any format: `goal@fps`, `goal@=…`, with `place` or without. No origin means unknown, for good, till a session decides that value again.
- What the player sets (`overrides`) isn't learned, and isn't in here.

## What it'd be

Next to the values, in the same entry, `origin`: `{"watts": o, "floor": o, "cpu_limited": o, "gfx": {key: o}, "raised": {key: o}, "no_raise": {key: o}, "lowered": {value: o}}`. Each `o`:

| Field | |
|---|---|
| `sid` | the session's own name (`id.sid`), random |
| `of` | a seal of the value, the way of playing (the entry's key), the game and that `sid`: with this installation's mark on `generic`, with the console's model on a known one (`identity.signed`) |

- **It signs the value too.** An older SweetSpot writes values and leaves `origin` as it was: if the value isn't the one that was signed, it's unknown.
- **By the game and the way of playing**, so one copied to another entry doesn't stand.
- **The mark is never in it**, and neither the seal nor `sid` go to the panel, the log or what's exported.
- With no mark that can be read on `generic`, or a session with no `id`: no origin. The value is learned all the same, as today.
- Two known consoles of the same model aren't told apart, as everywhere else.

## Who'd read it

Only `observed.learned_here`, instead of the watcher's own `origins`: every learned value it's given has to have its origin. One that hasn't, and it abstains, as now. **Today's learning would go on without
looking at it**: it decides the same.

## What it needs before it's built

- `check` and `unspent["was"]` keeping origins, and what's cut from `lowered`, `raised` and `no_raise` (the last 8 or 20) taking theirs along.
- `_update_tune` told which session it is: today it only gets a function. Without one (the panel), nothing new gets an origin.
- Room: some 60 bytes for each value.
- Tests: each row of the table; an estimate that's changed in part; a file from each older format, that stays unknown; an older version that writes in between and a newer one again; two installations with one
  file; a shortcut that changes hands and comes back; and that what's learned, the panel and what Optimize writes are the same with it and without it.
