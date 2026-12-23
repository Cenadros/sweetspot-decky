# Block 07, first part · The lowest power limit that holds the target

**Status: a pure module, `py_modules/advisor/powersearch.py`. Nothing calls it, shows it nor writes from it.** Made-up games only. Between
sessions: trying limits while playing isn't here.

## What it goes by

- **A limit is what the console was allowed to draw, not what it drew.** The search goes by limits. The watts measured are told next to
  each one, and only used to know whether a session that fell short had used all it was allowed.
- **Whether a session held is block 01's verdict** (`performance.verdict`): median and smoothness. There with stutters falls short. There,
  with nobody knowing how smoothly, neither holds nor falls short.
- **Played alike is `evidence.same_config`, but for the watts**: version, priority, target, FPS limit, charger, who sets the power, graphics,
  console, screen and resolution. Another way of playing is another search.
- **One limit from start to end, and the game's own** (`gains.power_fixed`), and one session counted once (`identity`). What isn't, is left
  out and says why.

## What's known of a limit

| | |
|---|---|
| holds, falls short | its last two sessions say so |
| held once, fell short once | there's only one |
| mixed, unclear | the last two don't agree; nor after three |

| State | |
|---|---|
| stable | it holds, and the step right under it falls short: **the lowest stable** |
| measured | it holds, and under it nobody knows, or it fell short only once: **the lowest measured**, and no more than that |
| contradiction | less was enough and more wasn't: one of them is seen again, and nothing is concluded till then |
| short, out of reach | those played fall short; so does the most the console takes |
| unconfirmed | nothing holds for sure yet |

At the least the console takes there's nothing under it to try: it's the lowest measured, not said to be the least the game needs.

## What would be played next

One step at a time, among the limits the console takes, as irregular as they are.

- **Down** only from a limit that holds, being at it, and with the resolution known.
- **Up** only if the sessions that fell short had drawn what they were allowed. If not, or if nobody knows, more watts aren't proposed.
- Nobody is sent back to a limit that fell short only to be surer of it: with 17 W holding and 15 W short once, it stays at 17, as measured.
- **In other hands, nothing**: an Auto-TDP, Power Control, a limit the player set, no way to set it, or no known steps. What's known is
  told all the same.

## Hypotheses, for block 09

Two sessions that agree, and three before it's left as unclear.

## Not here

The battery's drain and hours left; trying while playing; going up in graphics instead; how it lives with today's learning, that already
moves the watts (`learn.decide`); where it'd be kept, and what the player sees.
