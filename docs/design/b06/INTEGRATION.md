# Block 06 · Connecting what each setting is worth: design

**Status: a design. Step 1 is built ([IDENTITY](IDENTITY.md)): it's noted, and nothing uses it. Step 2 is on a test bench ([WATCHING](WATCHING.md)): the plugin doesn't call it.** It says how `gains.py` (pure, in main) would live with sessions and today's learning. What
the player sees needs its own design, validated before any code.

## Provisional design decisions (Dec 23)

They hold for the simulation, and may change with what real sessions show.

1. **The power stays fixed for the experiment, and isn't forced on the player.** If a limit or the context changes, the comparison is
   **paused**, what was measured is kept, and nothing is written over.
2. **With Power Control there will be fewer comparable sessions.** It says why and what to do. The power is never inferred, and nobody
   has to install it.
3. **A weak conclusion is only a hint, said as such, to play it again.** Never verified. It doesn't spend margin, change the
   recommendation, count as an improvement, **nor put one candidate before another**.
4. **What doesn't make up for it, or makes it worse, offers the last valid state**, with an explicit action and keeping what was edited
   later. Never by itself. More image with no measurable cost that keeps the target can be a benefit.
5. **The place is optional.** A conclusion is strong only if the player confirmed the same scene **in every session of both sides**, and
   everything else holds. It's never given to a session afterwards nor by default; without it, a hint.
6. **An experiment always ends** (below), and **one that was only offered never holds learning back**.
7. **Real sessions** need express permission and the player there, and start by watching without applying anything. Until then, only
   simulation.
8. A random identity for each session, careful with reloads and older records; a fingerprint of every setting that matters, the one that
   changes and its mirrors included; one experiment in each game.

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
- `evidence.sid` stays as it is: the panel and the controlled trial use it. Older rows go by it. The new identity goes in the
  row's `id`: `{"sid", "launch", "part", "doubt"}`, with the launch as a hash.
- **One place says which records are one session.** `gains.names_of` (#89) only looks at a `sid` at the top of the row and at when it
  ended; it doesn't know of launches nor parts. Before connecting them, `gains` has to use the identity module's.
- **A reload of the plugin with the game open** isn't another session: if the same launch can be told (the console's boot and when the
  game started), it goes on under its `sid`, as another part of it. All the parts are one observation, and as something went unseen in
  between, none of them is evidence, not the first one either. If it can't be told, it gets a new `sid` and is marked as doubtful.
- **A session whose identity is in doubt verifies nothing, and is never counted twice**: seen in parts, with its start unseen, or that
  may be another one already there. It stays in the history as a measurement.
- Two names for one session, or one name with two stories: nothing is concluded from any of them.
- Data brought from another console brings its sessions with their `sid`, and the context tells known consoles apart. **`generic` doesn't
  tell two unknown ones apart**: it's the name of all of them. A session on one is only taken for this console's if something else says
  so (a random mark of this installation, noted with the session); if not, it's history and an estimate, never a reference.

## Reference and candidate

An experiment is noted whole when it's **offered**, before anybody plays it:

| Field | |
|---|---|
| `id`, `at` | its own |
| `context` | `gains.context`: version, console, screen, resolution, charger, priority, target, FPS limit, power limit and who sets it |
| `key`, `keys`, `from`, `to`, `dir` | the one change, with the keys that move with it |
| `reference`, `candidate` | each one's values, its `print`, and its sessions (copies of what's compared, so the history may let go of them) |
| `state` | `offered` → `accepted` → `applied` → `playing` ⇄ `paused` → `kept`, `back`, `unclear` or `dropped`, with why |

- **One fingerprint for both sides, besides today's.** Today's `print` stays as it is: the history and `evidence.json` go by it. Next to
  it, each new session notes a whole one, made by the same function for the session and for the experiment. It goes over **every setting
  that matters to the image or its cost**: the priority's, the one that changes and its mirrors, and the rest of the graphics the file has
  (resolution, scale, upscaling and frame generation too), whoever writes them. What the game sets by itself is told apart. Two prints
  over different settings aren't "other graphics": they can't be compared. If the reference's sessions don't have it, they aren't a
  reference, and two new ones are asked for.
- **It's kept in `ctx0.whole` and `ctx1.whole`, not in their `gfx`.** `evidence` compares all of `gfx` from start to end: a setting nobody
  knows, saved by the game as it closes, would take today's verdict from a session that has it. Only the experiment looks at it, at both ends.
- **It isn't offered unless it can get somewhere**: the reference's whole print has to be known, with each key that moves at the value it
  moves from. Otherwise no session would ever count, and learning would be held for nothing.
- **What changed between them has to be the change proposed**, and nothing else: each setting's own mark is kept (a short hash, no value
  nor name), so it can be told which one moved. Two places of one setting that don't agree are no evidence.
- **Which sessions are the reference's**: the last ones of the same context and print from before it was applied, 3 at most. Never
  picked by how they went.
- **Which are the candidate's**: only those opened after the write was confirmed, with the candidate's print at both ends.
- One experiment at a time in each game. `compare(…, prints=…)` always gets both prints.

## Its life with today's learning

- **One hand on the graphics.** From when an experiment is **accepted** until it ends, `_learn_from` goes on classifying sessions and
  recommends nothing new: neither graphics nor watts. The player goes on doing what they want with both. While it's only offered,
  learning goes on as if it weren't there, and may change or withdraw the offer. `_check_session` is this same thing for the first step
  only, and goes away once this is in. One already open when updating ends by its own rules.
- **Who starts one**: the same two agreeing sessions as today (`gpu`: down; `spare`, in Balanced and Quality: up). `gains.propose`
  chooses the setting instead of the first of the cost order.
- **What pauses it**: the power or FPS limit, priority, target, screen, resolution or charger being another. Its sessions are kept and it
  says what's different; back to how it was, it goes on where it was left. A pause changes no limit, file nor recommendation.
- **What drops it**: another version of the game; the player editing, capturing or restoring one of its keys; another game taking the
  shortcut's id. What they did stays as they left it.
- **Who ends it**: `gains.compare`, then `gains.after`, and how sure it is decides what it may do:

| Conclusion | Strong | Weak |
|---|---|---|
| less image and better; or more image, better or with no measurable cost, **and the target held smoothly in every session with it** | a benefit: it may go to `tune.json` as any learned value once the player keeps it | "it seems to": play it again to know. Nothing changes |
| more image without the target held, or not known, whatever it gave | offers the last valid state, and says what it measured. The player may keep it as their own | the same as below |
| same or worse | offers the last valid state | "it doesn't seem to": play it again, and going back is there if the player wants it |
| unclear | said, with why, after two tries | the same |

- Before that, `gains.after`, `gains.propose` and `gains.conclude` look at how sure a conclusion is: a weak one is no reason to keep,
  to go back, to put a setting before another, nor to take that set for seen: it has to be playable again. It's kept apart, and told.
- **Going back** is a button, for the keys of the experiment and no others. The keys that move together are one setting: if one was
  edited since, or has another value, all of them stay as they are, it's said, and there's nothing to go back to nor to keep. Half of a
  pair is nobody's choice. The last valid state is the reference's, as noted, never worked out again.
- **The player may stop it at any time.** It ends as any other, with learning free at once.
- **An edit to one of its keys while it's only offered withdraws the offer**: it was made for other values.
- **Whether it may be applied is asked before writing** (its time, a pause, the reference's sessions). That it was applied is told
  afterwards, and always noted: with a pause or its time up in between, the change is in the file all the same, and going back is offered.
- **A session that counted and later turns out to be half of one, or to tell another story, stops counting.** If
  that leaves the reference short with the change applied, it ends there: it isn't played again, so it couldn't be concluded.
- **A damaged note is as if there were none.** One whose time can't be counted would hold learning for ever.
- A session that's no evidence (short, changed half way, frame generation) neither counts nor drops it.

### When it ends

With a strong conclusion, when it's reached. Without one, at whichever comes first:

- **three comparable sessions with the change**, and two or three before it: once it's applied the ones before can't grow, so waiting for
  their third would only be waiting for the 14 days. Without a confirmed place it always takes the third, though the first two agree; or
- **14 days with no comparable progress**, since it was accepted or since the last session that counted.

| | |
|---|---|
| What's progress | a session that counts for one side: whole, comparable, not in doubt, not one already counted, **and of a side that hasn't got its three**. One thrown out isn't, though it's kept and says why. With only two of the reference, the third of the candidate ends it: playing on doesn't keep it open |
| While it's paused | the 14 days go on: a context that never comes back doesn't leave it open. Coming back isn't progress by itself; a session that counts is |
| The clock going back | what's noted is the time gone by so far and the last date seen. A date before that one adds nothing and is the new one to count from: what went by isn't given back, and going back doesn't lengthen it for ever |
| The clock jumping ahead, or weeks away | they count as they come. A wrong clock may end it early, and that costs nothing: nothing is written, the hint stays and it may be tried again. The other way round, learning would stay stopped |

When it ends without a strong conclusion: learning goes on as it was before it was accepted, **nothing is written by itself**, the hint is
kept as a hint, and if the change is applied, going back to the last valid state is offered, without touching what was edited since. It may
be tried again when the player asks for it.

**Learning only looks at sessions played with the priority's own graphics** (`at_goal`, in `_learn_context`). With the change still in the
file it's free to go on and has nothing to go by. So what's offered at the end is two things: going back, or keeping it as the player's
own choice, as any edit made by hand. Until then it says that the test holds nothing back any more, and that
sessions played with that setting undecided may teach nothing. Neither is chosen for them.

### With Power Control

Its limit is only known when it was looked at. A session without it at both ends says: "I don't know which power limit it was played
with, so I can't compare it. Open SweetSpot with the game running, at the start and before closing it." It's still in the history. The
wording is for its design; the watts measured are never taken for a limit.

## Where it's kept

`experiments.json`: `{app id: {"open": {…} | null, "notes": gains.conclude()'s}}`. Its own file: `tune.json` keeps its shape and an earlier
version doesn't see this one. Read and written as the others kept by game are: whole or not at all, one that can't be read is never written
over, and it goes along with a shortcut's game when it changes hands. Notes: the last 12 contexts of each game.

## What it would write, and when

The game's files only through `apply_graphics`, asked for by the player and with the fingerprint of what they saw, as today. No experiment
starts, goes back or is kept by itself. Closing the plugin half way leaves it as it was noted.

## In steps, each its own PR

1. **Identity and fingerprint**: pure and apart first; then `sid` and the whole print in new sessions. No behaviour changes, and today's
   prints come out the same.
2. **Watching, simulated**: with every closed session of made-up games, what would be offered and concluded is worked out next to what
   `learn.decide` does. Nothing shown nor moved.
3. **The screens**, designed and validated.
4. **Connected**, with one hand on the graphics, on made-up games.
5. **Real sessions**, only with express permission and the player there: first watching, without applying anything; then one
   experiment, step by step. This is where the thresholds are looked at, in block 09.

## The place

When accepting, the player may name one ("the harbour, same route") or go on without it. With one, after each session they're asked
whether it was played there: yes, no or no answer, and only yes counts. The name of the experiment is no answer, nor is the one of the
session before. The answer goes in a field of its own, apart from the controlled comparison's `trial.scene`, that belongs to its trial;
`gains` is given it as the scene, and never the other one. The reference's sessions from before it was named have none, and aren't
given it: with a place, **both sides are played from then on**, the reference first and the change applied afterwards, and the ones of
each side are counted from there. One session not confirmed is enough for it to end as a hint. Without a place, the reference's
sessions from before count. Its screens are for the design.

## Tests it needs

On made-up games through the backend: shadows and reflections from the first offer to the third session; the plugin stopped and
reloaded at each state; the clock going back; a session saved twice; the history letting go of the reference; every way of pausing and
dropping it; an offer nobody accepts, with learning going on; the 14 days with pauses, thrown out sessions, a clock that goes back or
jumps, and the console off; the place confirmed in some sessions and not in others; going back with one of its keys edited since; a
weak conclusion changing nothing, and ending; learning going on afterwards; an edit or a capture half way; a setting said in two
places; a shortcut changing hands; data from before, with an experiment of `_check_session` open; going back to an earlier version and
coming again.
