# Block 05, first part · The first FPS and watts

`py_modules/advisor/firstguess.py` (pure), read by `_load_profile`, `_auto_fps` and `_power_part`. Nothing new on screen: two existing
places say the truth in other words (below).

## What was wrong

A profile's watts go with its FPS. `_load_profile` put them over the priority's automatic FPS and scaled from there: 28 W said for 45
FPS were proposed for 60, and 17 W measured at 60 for 40.

## Four numbers, each its own

| | |
|---|---|
| Asked | the player's FPS: always kept |
| Automatic | the one this game already uses; else a documented reference's; else the priority's, from the device's ladder |
| Reference | the profile's FPS and watts, together. *Documented*: a bundled profile's for this very device. *Measured*: played there and held; `"measured"` in the profile says at what |
| Observed | what sessions gave: learning's, and it goes before any of these |

Only Forza's Battery (60 FPS, 17 W) and Balanced (60 FPS, 25 W) are measured (docs/PLAN.md, Dec 14). Its Quality, 45 FPS at 28 W, is
documented: "meant for 40–45". Most other profiles say they're extrapolated. They're a place to start, never told as a measurement.
An AI's proposal isn't a documented target.

## Decided by the owner (Dec 23)

1. A documented reference is only where Automatic FPS **starts**. A target explicit, applied, waiting or verified stays, history
   included, and updating changes none.
2. Forza's Battery stays at 60 FPS and 17 W, its Quality at 45. At 40, it's an estimate and says why. General rules, no title's.
3. On a device nobody knows no watts are proposed without something reliable. Measuring and the rest go on; what's learned on it and
   the limits it reports count.

## Updating

Nothing is written on updating. A priority is in use with the ladder's target if it was applied, waits, has a limit of SweetSpot's or
was played or learned at that target; one only chosen isn't. From the first thing applied or played on, the target is noted
(`auto_fps`, with its console) and doesn't move if a later profile says another.

A limit SweetSpot left, or one accepted and waiting, for that same priority and target is recognised by its number (`before()`, what
earlier versions asked for) and goes on being what's proposed: updating neither offers to undo it nor drops it. It says it's kept,
and what the reference is. Learning goes before it; once restored, today's number is proposed.

Going back to an earlier version: it doesn't read `auto_fps` and goes by the ladder.

## The same game at 30, 40, 60 and 90 FPS

Watts, for a made-up profile with Forza's numbers (`block05` in `tests/clean_env.py`). Bold: the reference as it is.

| | Automatic | 30 | 40 | 60 | 90 |
|---|---|---|---|---|---|
| Ally X · Battery | **60 FPS, 17** | 12 | 14 | **17** | 22 |
| Ally X · Balanced | **60 FPS, 25** | 16 | 20 | **25** | 30, the most |
| Ally X · Quality | **45 FPS, 28** | 22 | 26 | 30, the most | 30, the most |
| Deck LCD · Battery | 30 FPS, 10 | 10 | 12 | 15 | 15 at 60 |
| Deck LCD · Balanced | 40 FPS, 15 | 14 | 15 | 15 | 15 at 60 |
| Deck LCD · Quality | 40 FPS, 15 | 15 | 15 | 15 | 15 at 60 |
| Nobody knows | the ladder's | none | none | none | none |

Every Deck number is a seed from another console, cut to its range. The estimates assume the watts over the device's lowest go with
the FPS: a hypothesis, not a measurement. "The most" may not be enough, and it's said.

**The graphics are the same in all of them**: today they go by the priority only. That's the second part.

## Words that change, in the places there are

- Under Automatic FPS: "45 FPS, this game's reference" instead of "from the priority", when it's that.
- Under the state, one line when the watts are an estimate from a reference, the most this console is asked for, kept from before,
  another console's, or none because it isn't known.

## Not in this part

- Candidates for the graphics from the file's legal values, chosen by the FPS asked for.
- Internal resolution, upscaling mode and frame generation told apart; generated FPS aren't rendered ones.
