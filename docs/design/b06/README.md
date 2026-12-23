# Block 06, first part · What each graphics setting is worth

**Status: a pure module, `py_modules/advisor/gains.py`. Nothing calls it, shows it nor writes from it.** Simulated games only.

## One change, one question

| | |
|---|---|
| Hypothesis | one setting, one step (`propose`), with every key its engine keeps with it. What the player set isn't moved |
| Reference and candidate | two sessions of each, alike in everything but the graphics: version, console, screen, resolution, charger, priority, target, FPS and power limits, and frame generation not on nor doubtful. Anything else is `incomparable` |
| Result | FPS, comparable lows, APU watts and temperature: from, to, difference, noise (`compare`) |
| Conclusion | better, worse, same or unclear; `need_more` asks for a third session when the two don't agree |
| Confidence | strong only in one same scene the player named, with its resolution known; weak otherwise |

- **Noise** is how far apart two sessions of the same thing were, and never under a floor. Less than that is no change.
- **At the FPS limit** the FPS say nothing: watts do, and without them it's unclear. The battery's drain is never watts.
- **Afterwards** (`after`): keep it, or go back to the reference if it got worse or gave nothing for what it takes from the image.
  Offered, never done by itself. A set of values already seen isn't proposed again, so there's no A → B → A.

## What's remembered (`conclude`)

By context: a gain found on one screen, limit or target says nothing of another. In that context, what gave the most comes first and
what gave nothing isn't lowered again. **Another version of the game forgets it**: what gave something before is only worth seeing
first, and it's told as that.

## Choosing among those that hold (`frontier`, `pick`)

Out go the ones another beats in both watts and image. Battery takes the fewest watts, Quality the best image, and Balanced one more
step of image than the most efficient if it takes up to 5 % more, or no more than the noise.

## Hypotheses, for block 09

The floors (FPS 3 %, lows 5 %, watts 3 % or 0.3 W, 2 °C), two sessions and a third, and the 5 % for a step of image.

## Before connecting it

- How it lives with today's learning (`learn.decide`, `_check_session`), that already lowers and raises a setting at a time.
- Where to keep the notes, and that earlier versions leave them alone.
- The visual cost is a number of steps on each setting's scale: a step of shadows isn't one of reflections to the eye.
- What the player sees and accepts: that needs a design.
