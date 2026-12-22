# Block 01 · What the panel says about smoothness

**Status: proposal. Nothing here is built.** It needs the usual round first: screens, blind review, the owner's word.

Block 01 changes what SweetSpot knows. This page is what the interface could say with it, and what already changed.

## Already changed (same cards, same layout)

| Where | Before | Now |
|---|---|---|
| Game state, list, library label, launch notice | never "Optimized" nor "Goal not reached" | both, with two sessions that agree. Their screens were approved in U1 (3, 4 and 5) |
| The note after a miss with no clear cause | "The processor limits it" | "Cause not known yet", and why it can't tell |
| The offer to raise the limit back | the text for a power-limited game, untrue here | "With the lower limit, your last two sessions didn't hold {fps} FPS steadily…" |
| The offer to undo a graphics raise | "it didn't reach {fps} FPS and the GPU was maxed out", untrue here | "With better graphics, your last two sessions didn't hold {fps} FPS steadily…" |
| "reaches {n}" in the state's line | under 95 % of the target | under 98 %, as "Goal not reached" |
| Measure, summary | "Target reached in {r} of {n} sessions" by the median alone | the same only if all held it smoothly; else how many of each: "Target, in 3 sessions: reached in 1 · not steady in 1 · can't tell in 1" |
| Measure, a session | "Target reached" by the median alone | the same only if smooth; else "The median is at the target, but it wasn't steady" / "but how steady it was isn't known" / "It can't be told whether it held the target" |
| Measure, a row | nothing about stutter | "Not steady ({fps} of {tgt})", where "Didn't reach the target" goes |
| Measure's margin | 97 % | 98 % (the number comes from the backend) |

The new texts are new wording in approved places: **to be validated with the rest.**

## Not shown yet

Measure no longer says "Target reached" of a session that stuttered or can't be judged. With today's lines it can't say
why; `get_sessions` already gives it (`perf.reasons`, `group.perf`).

1. **Why.** "Stutters: some moments fall under 48 FPS", "two readers disagreed", "it was played before this was measured".
2. **"Low FPS" says what it is**: "Slowest half-seconds · 53". With Power Control's readings, "not comparable" instead of
   a number.
3. **"Applied · not checked" with sessions played.** Say what's missing: "two sessions so far, and one stuttered". With
   Power Control, "open SweetSpot once while you play, so I know the limit".
4. **"Unstable" as a state of its own?** Now such a game stays "Applied · not checked". Block 02 lists it among the
   evidence states, so the proposal is to decide it there, once.

## Questions for the owner

- Does "slowest half-seconds" read well, or "worst moments"?
- Should a game that reaches its target but stutters be offered anything? Today: nothing, and nothing is spent.
- Between 90 % and 98 % of the target nothing is offered (55 of 60). Should it be, once block 09 has real numbers?
