# Block 07, first part · The lowest power limit that holds the target

**Status: a pure module, `py_modules/advisor/powersearch.py`. Measure tells what's known (below). Nothing proposes, keeps nor writes from it.** Made-up games only. Between
sessions: trying limits while playing isn't here.

## What it goes by

- **A limit is what the console was allowed to draw, not what it drew.** The search goes by limits. The watts measured are told next to
  each one, and only used to know whether a session that fell short had used all it was allowed.
- **Whether a session held is block 01's verdict** (`performance.verdict`): median and smoothness. There with stutters falls short. There,
  with nobody knowing how smoothly, neither holds nor falls short.
- **Played alike is `evidence.same_config`, but for the watts**: version, priority, target, FPS limit, charger, who sets the power, graphics,
  console, screen and resolution. Another way of playing is another search. A context given from outside has to be in the same hands as the
  power is now: if it says others, nothing is told of it (`context_mismatch`).
- **One limit from start to end, and the game's own** (`gains.power_fixed`), and one session counted once (`identity`). What isn't, is left
  out and says why.

## What's known of a limit

| | |
|---|---|
| holds, falls short | its last two sessions say so. An odd one before that is made up for if the last five say clearly the other thing |
| held once, fell short once | there's only one |
| mixed | the last one says something else than the rest: it's seen again, and an odd one alone undoes nothing nor asks for more watts |
| unclear | nor after five. **It didn't fall short**: it's never a reason to ask for more watts, nor to say the console can't |

| State | |
|---|---|
| stable | it holds, and the step right under it falls short: **the lowest stable** |
| measured | it holds, and under it nobody knows, or it fell short only once: **the lowest measured**, and no more than that |
| contradiction | less was enough and more wasn't, and nothing above both holds: one of them is seen again, and nothing is concluded till then. After five each, if where it's played goes on falling short for want of power, the step above is offered |
| short, out of reach | those played fall short; so does the most the console takes |
| unconfirmed | nothing holds for sure yet |
| unverified | nobody knows the resolution or the graphics: what was seen of each limit is told, and it proves nothing. Nothing is recommended nor asked for |

At the least the console takes there's nothing under it to try: it's the lowest measured, not said to be the least the game needs.

## What would be played next

Among the limits the console takes, as irregular as they are. Down or up, one step at a time; only seeing again one already played may be
further away.

- **Down** only from a limit that holds, being at it. If the one under it held once and it's
  there, it's seen again there.
- **Up** only if the last two sessions that fell short had **both** drawn what they were allowed, whichever came first. If one hadn't
  (`cause_unclear`), if neither had (`not_the_power`) or if one can't tell (`no_watts`), more isn't proposed. That it fell short is known all
  the same: one thing is missing the target, and another knowing why. One session alone asks for nothing more.
- Nobody is sent back to a limit that fell short only to be surer of it: with 17 W holding and 15 W short once, it stays at 17, as measured.
  **It costs watts**: in 60 made-up games where one session in ten goes the other way, none ended under what was needed, and 22 ended two
  steps or more above.
- **In other hands, nothing**: an Auto-TDP, Power Control, a limit the player set, no way to set it, or no known steps. What's known is
  told all the same.

## What Measure tells

`told()` gives the game's details (`energy_evidence`, `limits`) the state, the limits played and whose the limit is now: never `recommend` nor
`next`. **The lowest proven stable** and **the lowest measured** are told apart, each with what it rests on. The screen's place and its texts are
provisional design decisions, taken under delegated supervision, till they're validated.

- **The context is how the game is set up now**, not the last session's. If part of it can't be read, no session is told to be like it.
  Its watts are the only thing that isn't part of it, so Power Control's limit, unknown with the game closed, doesn't matter.
- **The steps** (`around`): the slider takes any watt, and SweetSpot's own start wherever the player's limit was, so 15 and 17 W aren't
  whole steps from 8. They're the ones played, and those in between wherever two are further apart than a step. **Right under it** is, then,
  a step of SweetSpot's or less (2 W, or 1 W on consoles that top out at 15): with 15 W short and 17 W holding, 16 may do, and nobody has tried it.
  The most a console takes is the known model's, or what the system says on one that isn't known, and it's read once for both the range and its step. If nobody says it, there's
  no step to go by and **nothing is told to be proven stable**, only measured. Learning's own step (`_tdp_step`) is another matter, and stays as it was.
- **Held under one that fell short, and over it too** (13 and 17 W held, 15 W didn't): the search goes on as `measured` at 17, but 17 isn't the
  lowest that held. Measure says that the sessions contradict each other, and each limit's row says what happened.
- **All of them fall short** is only said when every limit tried does, as it stands now: some may have held before, and each row says how many. With one in doubt (`mixed`, `unclear`, `smoothness_unknown`) it's
  told as not confirmed. Both are only how it's told: what the search gives is the same.
- A limit the player set in Steam is said to be theirs. Where SweetSpot had one before, and the player's is held from start to end, its sessions
  count like any other. Where it never had one, that limit isn't known as the game's own, and they don't. Nor do a power comparison's.
- With frame generation on, or an FPS limit still waiting, it says that and names no limit.
- It's worked out each time it's looked at, with the rest of Measure. This installation's mark is only read, never made.
- **Looking notes nothing.** Reading a game's setup notes things on the way: its original values, where its folders are, a target kept the old way. While
  `energy_evidence` reads (`_ONLY_LOOKING`, for that read alone) none of that's done, whoever looked at the game before. The panel and the sessions note it as ever.
  Which game a shortcut opens is another matter: it's seen to, and noted, around any call about it, so that nobody is told another game's data. That stays.

## Hypotheses, for block 09

Two sessions that agree, and five before it's left as unclear. That a session that fell short having drawn less than it was allowed still
counts for the limit under the lowest stable: its cause is told.

## Not here

The battery's drain and hours left; trying while playing; going up in graphics instead; how it lives with today's learning, that already
moves the watts (`learn.decide`); and where it'd be kept.
