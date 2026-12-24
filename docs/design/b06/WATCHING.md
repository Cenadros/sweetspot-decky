# Block 06 · Watching, with the sessions as they really are

**Status: step 2 of [INTEGRATION](INTEGRATION.md), on a test bench only. Nothing in the plugin calls it: nothing is shown, moved nor kept.** Made-up games, through
the plugin's real backend. Not tried on a console.

With each session that closes it works out what block 06 would offer and conclude, next to what today's learning says and to what it really did.

## The pieces

| | What it does |
|---|---|
| `advisor/watching.py`, `look(seen, rec, game, now)` | looks at one session: what'd be offered, what's being followed, what today's learning says. Gives back what it noted; it keeps nothing |
| `advisor/observed.py`, `game(...)` | puts together the `game` it's given, from what `main.py`'s own functions read. Pure: it opens nothing |
| `tests/watch_bench.py` | the only one that joins them with the backend: as each made-up session closes it reads, looks, and compares with what `_learn_from` changed in `tune.json` |

## What it goes by

- **The session as it's kept**: `id`, `ctx0.whole` and `ctx1.whole` ([IDENTITY](IDENTITY.md)), and today's print (`gfx.print`).
- **The print of the files, not the simulation's.** `gains.fingerprint` goes over key and value, and no session has it. With `game["print"]` and `game["prints"]` (`prints.now`,
  `prints.steps`) the reference is the print the session had, and the candidate's the one Optimize would leave. The same change written in another form (2.0 where it'd write 2) goes by the
  print it was played with.
- **Without them it's a simulation**, as before: the same answers, to the byte.
- **What moved is the change proposed and nothing else**: that's the whole print's to say (`identity.is_the_change`), and a texture the priority doesn't write is seen there.

## When it can't be told, it isn't a change

| | What happens |
|---|---|
| The file can't be read as it closes | what's offered or followed stays as it was: neither withdrawn, edited nor counted |
| The file isn't as it was played | nothing's offered: `graphics_moved` |
| Nobody can say what print it'd have | `print_unknown` |
| No whole print, or the key is in two files | `graphics_unknown` |
| A session with no `id` nor whole print (from before), a reload half way, a copy that tells another story | it's no reference: `reference_short` |
| A session of another console, or of another installation on `generic` | it doesn't count, vote nor move anything. Only its own ones are given to `gains.compare` |

## What today's learning had learned

- **What didn't hold and what the menu allows are two things.** A row's `cap` is only what the table says; what was raised once and didn't hold is `limits["no_raise"]`. The plugin mixes both in `cap`
  as it learns; here they're taken from where each one is.
- **If nobody knows where it was learned, nothing's said** (`no_today: "learned_unknown"`, and nothing's offered). `observed.learned_here`: an entry of `tune.json` has to say it was learned on this very
  console. An estimate, one that doesn't say, or any on `generic` (nothing signs them yet) doesn't. A test that was already going on goes on, by its own sessions.
- **While it checks its first step** (`_check_session`), that isn't looked at here: `no_today: "checking"`.

## Next to what it really did

`observed.beside_real`: `same`, `abstained` (it said why) or `other`. By what the file would end up with: two steps down from the last but one are the same as one. In the 14 made-up lives of the
tests, some 220 sessions through the real `_learn_from`: some 190 the same, the rest abstained, **and none was another**.

It's checked that looking changes nothing: every file of the plugin's data and of the games, before and after each look, and the same sessions with it and without it give the same learning, history,
file and panel.

## What it costs

Measured on an Ally X with a made-up game of a few settings: 12 ms to read and put together, 2 ms to look. Connected, it'd be once a session, out of the event loop.

## What's missing before connecting it

- Where it'd be kept, and for how long (INTEGRATION, "Where it's kept"). Here it only goes out as JSON and comes back.
- What reads in the bench (`gather`) would have to be the plugin's. It only reads, but some of `main.py`'s readers save something the first time (a game's original values); in the bench they already had.
- Today's learning signing what it learns on `generic`, and saying where each limit was learned when it's an estimate.
- Real sessions: only with express permission and the player there (step 5).
