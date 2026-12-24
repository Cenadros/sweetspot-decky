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
- **Without them it's a simulation**, as before, and it answers the same, but for three things that were wrong in both: a value written in another form isn't an edit, nor is a file that can't be read,
  and "everything at its lowest" isn't said with no graphics it could lower.
- **What moved is the change proposed and nothing else**: that's the whole print's to say (`identity.is_the_change`), and a texture the priority doesn't write is seen there.

## When it can't be told, it isn't a change

| | What happens |
|---|---|
| The file can't be read as it closes | what's offered or followed stays as it was: neither withdrawn, edited nor counted |
| The file isn't as it was played | nothing's offered: `graphics_moved` |
| Nobody can say what print it'd have | `print_unknown` |
| The values are the ones it was offered from, in another form | the offer stays, and that session isn't one more to compare with |
| No whole print, or the key is in two files | `graphics_unknown` |
| A session with no `id` nor whole print (from before), a reload half way, a copy that tells another story | it's no reference: `reference_short` |
| A session of another console, or of another installation on `generic` | it doesn't count, vote nor move anything. Only its own ones are given to `gains.compare` |

## What today's learning had learned

- **What didn't hold and what the menu allows are two things.** A row's `cap` is only what the table says; what was raised once and didn't hold is `limits["no_raise"]`. The plugin mixes both in `cap`
  as it learns; here they're taken from where each one is.
- **If nobody knows where it was learned, nothing's said** (`no_today: "learned_unknown"`, and nothing's offered). A test that was already going on goes on, by its own sessions.
  - **`place` doesn't say it.** An entry of `tune.json` says where it was played last: what came from an older version, or from another console, gets this one's at its next session.
  - **Only what was seen being learned is known** (`observed.attest`, `learned_here`): from an entry that held nothing, each close that's watched signs what it holds then. One thing in it that wasn't seen,
    and none of it is gone by, for good: till the player has it forgotten, or the plugin itself lets go of it. An estimate is never known.
  - The signature is of that way of playing, that game, and the console (a known one by its model, as everywhere else: two of the same one aren't told apart): on `generic`, with this installation's mark. It's kept with what's watched (`origins`), and not in `tune.json`.
- **If the plugin's votes aren't the ones seen here** (it had some before anybody watched, or it wasn't watched for a while): `no_today: "started_late"`, till it starts counting again.
- **After an update** what the plugin forgets is forgotten here before looking.
- **While it checks its first step** (`_check_session`), that isn't looked at here: `no_today: "checking"`.

## Next to what it really did

`observed.beside_real`: `same`, `abstained` (it said why) or `other`. By what the file would end up with: two steps down from the last but one are the same as one. In the 14 made-up lives of the
tests, some 220 sessions through the real `_learn_from`: some 190 the same, the rest abstained, **and none was another**. In most of the same ones neither had anything to say; in some 60 both decided the same
(two thirds watts, one third graphics), and the test counts those by themselves.

It's checked that looking changes nothing: every file of the plugin's data and of the games, before and after each look, and the same sessions with it and without it give the same learning, history,
file and panel.

## What it costs

Measured on an Ally X with a made-up game of a few settings: 12 ms to read and put together, 2 ms to look. Connected, it'd be once a session, out of the event loop.

## What's missing before connecting it

- Where it'd be kept, and for how long (INTEGRATION, "Where it's kept"). Here it only goes out as JSON and comes back.
- What reads in the bench (`gather`) would have to be the plugin's. It only reads, but some of `main.py`'s readers save something the first time (a game's original values); in the bench they already had.
- **Today's learning saying where each thing was learned.** Without it, a console that had learned something before watching gets nothing said of it: most of the ones there are now. It'd need to be written
  as it's learned, on known consoles too.
- Only ini files, on battery, on the console's own screen and at each priority's own target have been through the bench. JSON, registry and Unreal's double settings have their tests in
  `prints.py`, and not here.
- Real sessions: only with express permission and the player there (step 5).
