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
| The file can't be read as it closes | what's offered or followed stays as it was: neither withdrawn, edited nor counted, unless it's the player's or the game's by now |
| The file isn't as it was played | nothing's offered: `graphics_moved` |
| Nobody can say what print it'd have | `print_unknown` |
| The values are the ones it was offered from, in another form | the offer stays, and that session isn't one more to compare with |
| No whole print, or the key is in two files | `graphics_unknown` |
| A session with no `id` nor whole print (from before), a reload half way, a copy that tells another story | it's no reference: `reference_short` |
| A session of another console, or of another installation on `generic` | it doesn't count, vote nor move anything. Only its own ones are given to `gains.compare` |

## With nothing to go by of its graphics

It says why, in `no_today` and `no_offer`, and nothing else (`observed.why_blind`, `blind`). The session is counted, and what was measured is in the history as ever. What was going on stays, though its
time is up: it isn't ended while going back can't be told. (Nobody's told then what the game writes.)

| | |
|---|---|
| `no_profile` | nothing's known of it: just installed, or what it writes can't be read |
| `no_settings_file` | there's a profile, and it doesn't say which file |
| `format_unknown` | a format that isn't read. No profile there is says one. The backend itself stopped if one did (`_on_start`): seen here, and put right apart |
| `file_missing` | it isn't where it says |
| `not_editable` | it's read, and there's nothing its priority would write |

From the session after the plugin finds its settings it's as any other game. The ones from before are no reference.

## What the game writes by itself

Optimize doesn't write it ([APPLIED](APPLIED.md#a-step-down-that-optimize-doesnt-write)), so there'd be no change to look at.

- **It isn't tried**, up nor down, nor is anything that goes with it by any row. The rest is tried as if the game's were the player's: left where it is. If there'd have been something to try but for that, it says `the_games`; if not, `nothing_to_try`.
- **If the game takes what was offered, the offer is gone**, though the file has the very change: nobody accepted it.
- **If it takes what was being followed, that ends there** (`the_games`), whatever the file has, though its time is up, and also if the file can't be read just then: no result, no hint, nothing learned, and no going back offered. With some that go together, by any row, one is enough, and the other stays as it was left. If it's the player's too, it's `edited`, as ever.
- One that waits from another installation goes on waiting, and going back isn't offered meanwhile.
- **What's decided and what'd be written are told apart.** The plugin may still say to take back a raise of the game's. `today` and `today_moves` are what it says, and `not_written` which of those wouldn't get to the file. Nothing of that changes what's compared with the plugin.

What it doesn't see:

- **Only what it's told** (`by_the_game`, from what the last Optimize saw). Till then, a change the game made looks like the player's: if it's the one offered, it's followed, and may end in a hint, that stays noted. A hint is only told: it changes nothing of what's tried.
- It goes by key, not by file: with one key in two files, and only one the game's, it's left out whole, and `not_written` names it though the other file would get it.
- With no prints of the files nothing's tried, as before: `print_unknown`, or `the_games` if there was nothing else.

## Unreal's second place

A group (`sg.*`) and its second place are one change: Optimize moves both, though the table and what's learned only name the group. So what's offered moves both, and what's said of today's learning is what both
would be left at. With one of them set by the player they don't agree, nobody here knows which one the game goes by, and nothing's offered (`graphics_unknown`); today's learning goes on, and it's told the same.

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

**On more games and places** (`tests/test_watching_wide.py`): an ini and a JSON file, Unreal's, with either place set by the player, and a shortcut with its own prefix; on battery, on the charger, on another screen
and both; at the priority's FPS and at one of the player's. From the first session to the end of what's followed, and in 12 lives that change of place and target half way, **none was another**. In those it abstains more than
it speaks (131 of 190): what was learned at one place is only an estimate at the next.

It's checked that looking changes nothing: every file of the plugin's data and of the games, before and after each look, and the same sessions with it and without it give the same learning, history,
file and panel.

## What it costs

Measured on an Ally X with made-up games: 11 ms to read and put together with a few settings, 80 to 100 with Unreal's 28, and 1 or 2 to look. Connected, it'd be once a session, out of the event loop.

## What's missing before connecting it

- **What's noted is of a game, not of an id.** A shortcut's may be another game's one day: what was noted has to be put away and brought back with the rest of its data (`_change_hands`). The bench does it by itself.
- Where it'd be kept, and for how long (INTEGRATION, "Where it's kept"). Here it only goes out as JSON and comes back.
- What reads in the bench (`gather`) would have to be the plugin's. **Asking for a game's profile isn't only reading**: the
  first time, `main.py` keeps its original values (`_baseline`). The bench works them out without keeping them (`only_reading`); connected, it'd need a way that doesn't write.
- **Today's learning saying where each thing was learned** ([ORIGIN](ORIGIN.md), a design). Without it, a console that had learned something before watching gets nothing said of it: most of the ones there are now. What was learned before stays
  unknown: it isn't given an origin.
- The registry, the rest of the formats, Power Control and an Auto-TDP haven't been through the bench.
- Real sessions: only with express permission and the player there (step 5).
