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
- **At the FPS limit** the FPS say nothing: watts do, and without them it's unclear. The battery's drain is never watts.
- **Afterwards** (`after`): keep it, or go back to the reference if it got worse or gave nothing for what it takes from the image.
  Offered, never done by itself. More image isn't kept either if the target was held
  and isn't any more. A set of values already seen isn't proposed again, so there's no A → B → A; one that wasn't clear is tried twice.

## What's remembered (`conclude`)

By context: a gain found on one screen, limit or target says nothing of another. Each step of a
setting, each way, has its own conclusion. What gave the most comes first, as a share of what there was; a step that gave nothing or
made it worse isn't tried again there, and one that wasn't clear goes behind. **Another version of the game forgets it**: what gave something before is only worth seeing
first, and it's told as that.

## Choosing among those that hold (`frontier`, `pick`)

Out go the ones another beats in both watts and image. Battery takes the fewest watts, Quality the best image, and Balanced, from the
most efficient, the next with more image if it takes up to 5 % more, or no more than the noise. (The plan says one more level. If
two more take no more watts than one, they're taken: otherwise a better option would lead to a worse choice.)

## Hypotheses, for block 09

The floors (FPS 3 %, lows 5 %, watts 3 % or 0.3 W, 2 °C), two sessions and a third, and the 5 % for a step of image.

## What it doesn't move

What the player set, textures upwards, a setting of no known kind, one said in two places that don't agree, and anything of frame
generation.

## Before connecting it

- How it lives with today's learning (`learn.decide`, `_check_session`), that already lowers and raises a setting at a time.
- Where to keep the notes, and that earlier versions leave them alone.
- The visual cost is a number of steps on each setting's scale: a step of shadows isn't one of reflections to the eye.
- What the player sees and accepts: that needs a design.
