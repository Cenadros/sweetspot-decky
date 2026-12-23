# Block 06 · Connecting what each setting is worth: design

**Status: a proposal. Nothing here is built.** It says how `gains.py` (#89, pure) would live with sessions and today's learning. What the
player sees needs its own design, validated before any code.

## What the code has today

| | Today | Why it isn't enough |
|---|---|---|
| A session's identity | none of its own. `evidence.sid` puts together when it closed, to the minute, how long it was and its figures | the clock can go back, and a row with something noted later may read as another |
| Its graphics | `ctx0/ctx1.gfx.print`: a fingerprint of the keys **the priority writes**, by file, key and value | `gains.fingerprint` is another one, by key and value; and a setting the priority didn't write isn't in it, so changing it doesn't show |
| History | the last 30 of each game; `evidence.json` keeps 6 of each way | a reference may be pushed out while its candidate is played |
| Who changes graphics | `learn.decide` (a step after two sessions) and `_check_session` (only the first one, by 6 % of FPS) | two hands on the same setting |

## Session identity

- A session gets a random `sid` when the game opens, and keeps it: in its row, in the samples of `evidence.json` and in the experiment.
  Random, so it says nothing of the player or the console.
- `evidence.sid` stays as it is: the panel and the controlled trial use it. Older rows go by it, and `gains.names_of` already looks at
  both, so a new row and an old copy of it are one session.
- Two names for one session, or one name with two stories: nothing is concluded from any of them.
- Data brought from another console brings its sessions with their `sid`; the context already tells them apart.

## Reference and candidate

An experiment is noted whole when it's **offered**, before anybody plays it:

| Field | |
|---|---|
| `id`, `at` | its own |
| `context` | `gains.context`: version, console, screen, resolution, charger, priority, target, FPS limit, power limit and who sets it |
| `key`, `keys`, `from`, `to`, `dir` | the one change, with the keys that move with it |
| `reference`, `candidate` | each one's values, its `print`, and its sessions (copies of what's compared, so the history may let go of them) |
| `state` | `offered` → `accepted` → `applied` → `playing` → `kept`, `back`, `unclear` or `dropped`, with why |

- **One fingerprint for both.** A single function makes the `print` of a set of entries, for `_gfx_now` and for the experiment. Both
  prints go over the same keys: the priority's and the ones that change. If the reference's sessions were played without the changed
  key in their print, they aren't a reference: two new ones are asked for.
- **Which sessions are the reference's**: the last ones of the same context and print from before it was applied, 3 at most. Never
  picked by how they went.
- **Which are the candidate's**: only those opened after the write was confirmed, with the candidate's print at both ends. The first
  one after an update of the game isn't.
- One experiment at a time in each game. `compare(…, prints=…)` always gets both prints.

## Its life with today's learning

- **One hand on the graphics.** With an experiment open, `_learn_from` goes on classifying sessions and moves nothing: neither graphics
  nor watts, that have to stay still. `_check_session` is this same thing for the first step only, and goes away once this is in. One
  already open when updating ends by its own rules.
- **Who starts one**: the same two agreeing sessions as today (`gpu`: down; `spare`, in Balanced and Quality: up). `gains.propose`
  chooses the setting instead of the first of the cost order.
- **Who ends it**: `gains.compare`, then `gains.after`. `kept` goes to `tune.json` as any learned value, so everything that reads it
  works as it does; `back` offers the reference's values.
- **What drops it** (`dropped`, and the reference is offered back if it was applied): the game's version, priority, target, power or FPS
  limit, screen or charger changing for good; the player editing or capturing one of its keys; a Restore; another game taking the
  shortcut's id; frame generation turned on.
- A session that's no evidence (short, changed half way, another charger that day) neither counts nor drops it.

## Where it's kept

`experiments.json`: `{app id: {"open": {…} | null, "notes": gains.conclude()'s}}`. Its own file: `tune.json` keeps its shape and an earlier
version doesn't see this one. Read and written as the others kept by game are: whole or not at all, one that can't be read is never written
over, and it goes along with a shortcut's game when it changes hands. Notes: the last 12 contexts of each game.

## What it would write, and when

The game's files only through `apply_graphics`, asked for by the player and with the fingerprint of what they saw, as today. No experiment
starts, goes on or goes back by itself. Closing the plugin half way leaves it as it was noted.

## In steps, each its own PR

1. **Identity and fingerprint**: `sid` in new sessions, one `print` function. No behaviour changes; the prints of what's already in the
   history have to come out the same.
2. **In the shade**: with every closed session, what would be offered and concluded is worked out and noted in the log, next to what
   `learn.decide` does. Nothing shown nor moved. This is where the thresholds meet real sessions, for block 09.
3. **The screens**, designed and validated.
4. **Connected**, with one hand on the graphics.

## To be decided by the owner

1. **Watts stay still while an experiment is open** (up to three sessions a side). Proposed: yes; it's what makes it say something.
2. **Power Control's limit is only known if the panel was opened**: most of its sessions couldn't be compared. Either it's accepted, or
   reading its limit without the panel is looked into. Proposed: accept it, and say it.
3. **Where nobody names the scene, the confidence is weak.** Proposed: a weak conclusion may be offered, said as such, and never counts as
   verified.
4. **Something that gives nothing for its image** goes back by offering it. Proposed: only offered.
5. **Step 2 needs real sessions**: it's the first one that has to be installed. When, is yours to say.

## Tests it needs

On made-up games through the backend: shadows and reflections from the first offer to the third session; the plugin stopped at each
state; the clock going back; a session saved twice; the history letting go of the reference; every way of dropping it; an edit or a
capture half way; a setting said in two places; a shortcut changing hands; data from before, with an experiment of `_check_session` open;
going back to an earlier version and coming again.
