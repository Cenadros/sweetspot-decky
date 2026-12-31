# Block 06, first part · What each graphics setting is worth

**Status: a pure module, `py_modules/advisor/gains.py`. Nothing calls it, shows it nor writes from it.** Simulated games only.

## One change, one question

| | |
|---|---|
| Hypothesis | one setting, one step (`propose`), with every key its engine keeps with it. What the player set isn't moved |
| Reference and candidate | two sessions of each, alike in everything but the graphics: version, console, screen, resolution, charger, priority, target, FPS and power limits, and frame generation not on nor doubtful. Each side is one set of graphics, and not the same: mixed, equal or others than the ones proposed prove nothing. Anything else is `incomparable`; a session that says nothing is left out, and the rest count |
| Result | FPS, comparable lows, APU watts and temperature: from, to, difference, noise (`compare`) |
| Conclusion | better, worse, same or unclear; `need_more` asks for a third session of the side that doesn't agree, the reference's too; if it still doesn't, unclear |
| Confidence | strong only in one same scene the player named, with its resolution known; weak otherwise |

- **Noise** is how far apart two sessions of the same thing were, and never under a floor. Less than that is no change, nor is crossing
  the target by a few tenths.
- **The target comes first.** If every session of the candidate holds it less than every one of the reference, nothing else it gives
  (fewer watts, better lows) is an improvement: it isn't kept nor remembered as one (`target_lost`). If only some do, it's seen again
  (`target_doubtful`), with nothing else moving too, and if a third doesn't settle it, nobody knows. Smoothness that
  couldn't be seen isn't the target lost: it's said apart (`smoothness_unknown`), and it's no improvement either.
  That goes both ways (`less`): not seen in the reference, one that stutters with the change hasn't lost it either. Nor is it a notice of
  "worse during the test", nor holding it more (`holds_more`): only another reader.
- **Lows go by the sessions that have them**, at least two of each side: one that another reader measured says nothing of them, and doesn't
  hide a fall the others repeat. With fewer, they aren't known: neither better nor worse.
- **The power limit doesn't move**: one, known at both ends, and the same. An Auto-TDP, one that waits, one the player moved, one nobody
  set or one that can't be read may be measured, and proves nothing of the graphics (`power_not_fixed`).
- **Nothing changed while it was played**, by what was noted at both ends and in between, and not by its verdict, that may have been
  worked out later (`not_the_same_throughout`). It stays as a measurement.
- **No session is on both sides**, nor does one name say two things: then nothing is concluded from any of them
  (`session_on_both_sides`, `identity_conflict`).
- **One session is one observation**, by its own identity: given twice, or looked at again with something noted on it, it counts once,
  and concluding from the same ones again isn't another try.
- **At the FPS limit** the FPS say nothing: watts do, and without them it's unclear. The battery's drain is never watts.
- **Afterwards** (`after`): keep it, or go back to the reference if it got worse or gave nothing for what it takes from the image.
  Offered, never done by itself. **More image is only kept if every session with it
  held the target, and smoothly**, also if it measures better (more FPS, fewer watts): below it, or if it can't be told, going back is
  offered, with what it did give said as a measurement (`measured`), and not as room to spend. It's remembered as such: it's no reason to
  try a raise before the rest, nor to rule it out with something else lowered. Lowering something that does give FPS is a gain though the
  target is still out of reach. The player may keep any of them as their own. A set of values already seen isn't proposed again, so there's no A → B → A; one that wasn't clear is tried twice.
  `compare` may ask for a third session of the reference; in a test, with the change already applied, there won't be any, and it ends (INTEGRATION).

## What's remembered (`conclude`)

By context: a gain found on one screen, limit or target says nothing of another. Each step of a
setting, each way, has its own conclusion. What gave the most comes first, as a share of what there was; a step that gave nothing or
made it worse isn't tried again there, and one that wasn't clear goes behind. **Another version of the game forgets it**: what was seen before doesn't change which
one comes, lowering nor raising, also once something else has been concluded there. That one gave something before is told, if it's the one that comes ([BUILDS](BUILDS.md)).

## Choosing among those that hold (`frontier`, `pick`)

Out go the ones another beats in both watts and image. Battery takes the fewest watts, Quality the best image, and Balanced, from the
most efficient, one with at least a step more of image if it takes up to 5 % more APU watts than that one. **Decided by the
owner (Dec 23)**: at least one, among those no other beats; and the 5 % is the most in all, never for each step nor added up. Where the
noise is bigger than that 5 %, nobody can tell, and it stays with the most efficient: with the floor of 0.3 W, that's so under 6 W.

Only those said to hold with an explicit yes, with APU watts above zero and an image, both finite, are chosen from; with none, nothing is. A noise that's negative or
not a finite number is one nobody knows. The order they come in doesn't count: with the same watts and image twice, it's the one whose noise is known, and is less.

**From sessions to candidates** (`measured`): each set of graphics, by its last sessions, two at least, played as now, at this version, in the one place the player said,
with its resolution known. The watts are the median of the processor's, their noise is `noise`'s (one session with none, or that aren't a finite number above zero, and the set wasn't measured), and it holds its target only if all of them did, smoothly. The rest
is left out, with why. `tests/test_measured.py` goes from the sessions to the choice. Nothing calls it either.

**What's missing is the image's order.** It's given, and a set without it is no candidate. On one setting's own scale the step is one. Between settings nobody has decided how
a step of shadows compares with one of reflections, and it isn't made up here: it's a product decision still to be taken.

## Hypotheses, for block 09

The floors (FPS 3 %, lows 5 %, watts 3 % or 0.3 W, 2 °C), two sessions and a third, and the 5 % for a step of image.

## What it doesn't move

Every key that would move is looked at by its own name, scale and menu, and if one can't, none does. What the player set, what the
game's menu hides, textures or their memory upwards, what's never raised or is at its most, a value one of its places doesn't take, a setting of no known kind, one said in two places that don't agree, and anything of frame
generation.

## The plan's exit

Shadows that give nothing, and reflections that clearly do: the next recommendation puts reflections first in that context, keeps the player's own, and forgets it in another build till it's confirmed again. **It holds in simulation**, in two ways:

| | By each module, on made-up sessions | From end to end, `tests/test_plan_exit.py` |
|---|---|---|
| Reflections next, in that context only (from end to end, not at another power limit) | `test_gains.py`, `shadows_that_give_nothing_and_reflections_that_do` | `reflections_come_next` |
| The player's own, and what the game writes | the same one; `test_proposals.py`, `one_that_the_game_writes_isnt_lowered` | `whats_the_players_or_the_games_stays` |
| Another build, till it's seen there | `test_gains.py`, `another_version_of_the_game_forgets_till_it_is_seen_again`; `test_build_back.py` | `an_update_forgets_it_till_its_seen_again` |
| A weak one doesn't reorder | `test_gains.py`, `a_weak_one_is_only_a_hint` | `a_hint_doesnt_put_it_first` |

From end to end is with the backend's own sessions, files and prints: what's proposed (`proposals`) is offered, accepted at a place, applied, played and concluded (`experiment`), noted (`gains`), and proposed again.

**No module joins them: the test does it.** What it does by hand is what's missing to connect it:

1. **Today's learning has to wait for an answer.** It writes its step in what's recommended as soon as two sessions agree. With that pending, the test of another setting isn't proposed (`print_unknown`), for Optimize would write both (`with_todays_learning_not_waiting`). [INTEGRATION](INTEGRATION.md) only has it wait from when a test is accepted: that isn't enough by itself. [PENDING](PENDING.md) proposes how, and tries it. In the other tests it's stopped whole, its votes too.
2. **Whoever keeps the test under way**, its place and the answers: from the offer to `remember`, and `answer` once it's over. `watching` doesn't ask for a place, so by itself it only comes to hints.
3. **Writing a test's change without making it what's recommended**, till it's kept. Here it goes to what's learned as it's applied, and going back leaves the earlier value there as learned. And keeping it as the player's own (`mine`) has to be written as an override.
4. **Putting together what `choose` is given**, the bench's `gather` and how it'd be played now (`prints.context`; here, the last session's).
5. **Noting the hints** (`gains.conclude`): `remember` only notes what's sure.

To confirm it in the new build, the test has the player ask for the reflections: by itself, the shadows would be tried first there.

Seen on the way: a test the player asks for by themselves is worked out without the notes, so that it can be tried again; so what a hint or the build before said of it isn't told there. It doesn't change which one is proposed by itself.

## Before connecting it

- How it lives with today's learning (`learn.decide`, `_check_session`), that already lowers and raises a setting at a time.
- Where to keep the notes, and that earlier versions leave them alone.
- The visual cost is a number of steps on each setting's scale: a step of shadows isn't one of reflections to the eye.
- What the player sees and accepts: that needs a design.
