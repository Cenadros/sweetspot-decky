# Block 06 · Connecting what each setting is worth: design

**Status: a design, with the owner's decisions in it. Nothing here is built.** It says how `gains.py` (#89, pure) would live with
sessions and today's learning. What the player sees needs its own design, validated before any code.

## Decided by the owner (Dec 23)

1. **The power stays fixed for the experiment, and isn't forced on the player.** If a limit or the context changes, the comparison is
   **paused**, what was measured is kept, and nothing is written over.
2. **With Power Control there will be fewer comparable sessions.** It says why and what to do. The power is never inferred, and nobody
   has to install it.
3. **A weak conclusion is only a hint, said as such, to play it again.** Never verified; by itself it doesn't spend margin, change the
   recommendation nor count as an improvement.
4. **What doesn't make up for it, or makes it worse, offers the last valid state**, with an explicit action and keeping what was edited
   later. Never by itself. More image with no measurable cost that keeps the target can be a benefit.
5. **Real sessions wait for the owner's express permission, with them there**, and start by watching without applying anything. Until
   then, only simulation.

Accepted too: a random identity for each session, careful with reloads and older records; a fingerprint of every setting that matters,
the one that changes and its mirrors included; one experiment in each game.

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
  between, none of them is evidence, not the first one either. If it can't be told, it gets a new `sid` and is marked as doubtful: neither counts together with the one before.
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
| `state` | `offered` → `accepted` → `applied` → `playing` ⇄ `paused` → `kept`, `back`, `unclear` or `dropped`, with why |

- **One fingerprint for both sides, besides today's.** Today's `print` stays as it is: the history and `evidence.json` go by it. Next to
  it, each new session notes a whole one, made by the same function for the session and for the experiment. It goes over **every setting that matters to the image or its cost**: the priority's, the one that changes and its mirrors, and the rest
  of the graphics the file has (resolution, scale, upscaling and frame generation too), whoever writes them. What the game sets by
  itself is told apart. Two prints over different settings aren't "other graphics": they can't be compared. If the reference's sessions
  don't have it, they aren't a reference, and two new ones are asked for.
- **What changed between them has to be the change proposed**, and nothing else: each setting's own mark is kept (a short hash, no value
  nor name), so it can be told which one moved. Two places of one setting that don't agree are no evidence.
- **Which sessions are the reference's**: the last ones of the same context and print from before it was applied, 3 at most. Never
  picked by how they went.
- **Which are the candidate's**: only those opened after the write was confirmed, with the candidate's print at both ends. - One experiment at a time in each game. `compare(…, prints=…)` always gets both prints.

## Its life with today's learning

- **One hand on the graphics.** With an experiment open, `_learn_from` goes on classifying sessions and recommends nothing new: neither
  graphics nor watts. The player goes on doing what they want with both. `_check_session` is this same thing for the first step only, and
  goes away once this is in. One already open when updating ends by its own rules.
- **Who starts one**: the same two agreeing sessions as today (`gpu`: down; `spare`, in Balanced and Quality: up). `gains.propose`
  chooses the setting instead of the first of the cost order.
- **What pauses it**: the power or FPS limit, priority, target, screen, resolution or charger being another. Its sessions are kept and it
  says what's different; back to how it was, it goes on where it was left. A pause changes no limit, file nor recommendation.
- **What drops it**: another version of the game; the player editing, capturing or restoring one of its keys; another game taking the
  shortcut's id. What they did stays as they left it.
- **Who ends it**: `gains.compare`, then `gains.after`, and how sure it is decides what it may do:

| Conclusion | Strong | Weak |
|---|---|---|
| better, or more image with no measurable cost and the target held | a benefit: it may go to `tune.json` as any learned value once the player keeps it | "it seems to": play it again to know. Nothing changes |
| same or worse | offers the last valid state | "it doesn't seem to": play it again, and going back is there if the player wants it |
| unclear | said, with why, after two tries | the same |

- Before that, `gains.after`, `gains.propose` and `gains.conclude` have to look at how sure a conclusion is, which they don't yet: a weak
  one is no reason to keep, to go back, to put a setting before another, nor to take that set for seen: it has to be playable again.
- **It always ends.** Ordinary sessions have no scene, so by themselves they only give weak conclusions, and an experiment that waited for
  a strong one would keep today's learning stopped for ever. See below what's proposed.
- **Going back** is a button, for the keys of the experiment and no others. A key edited since keeps the player's value, and it's said.
  The last valid state is the reference's, as noted, never worked out again.
- A session that's no evidence (short, changed half way, frame generation) neither counts nor drops it.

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
5. **Real sessions**, only with the owner's express permission and with them there: first watching, without applying anything; then one
   experiment, step by step. This is where the thresholds are looked at, in block 09.

## Still to be decided by the owner

1. **How a conclusion gets to be strong.** It takes the same scene in all its sessions, told by the player. Proposed: when accepting the
   experiment it says so and lets them name a place ("the harbour, same route") or go on without one; with a name, each session is asked
   whether it was played there. Without it, only hints. Its screens are for the design.
2. **When it ends without one.** Proposed: with 3 sessions of each side, or 14 days without playing, it ends as a hint, nothing changes, and
   today's learning goes on as it was. The hint may be tried again when the player asks for it, not by itself.

## Tests it needs

On made-up games through the backend: shadows and reflections from the first offer to the third session; the plugin stopped and
reloaded at each state; the clock going back; a session saved twice; the history letting go of the reference; every way of pausing and
dropping it; going back with one of its keys edited since; a weak conclusion changing nothing, and ending; learning
going on afterwards; an edit or a capture half way; a setting
said in two places; a shortcut changing hands; data from before, with an experiment of `_check_session` open; going back to an earlier
version and coming again.
