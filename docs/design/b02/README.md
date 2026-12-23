# Block 02 · What the panel says about applying

**Status: proposal. No new screen is built.** It needs the usual round first: screens, blind review, the owner's word.

## Already changed (same places)

| Where | Now |
|---|---|
| Optimize's notice | one new reason, "the recommendation changed while it was on screen: look at it and press again" |
| Restore's notice | adds "Not applied: FPS limit." when that part couldn't be asked |
| Optimize's notice, not confirmed | "Not confirmed yet: {parts}.", where it said Steam had to confirm it (it may be Power Control) |
| "Lower to N FPS" and Restore | also off while something is being applied |
| Notice when a waiting power limit is handed over | "saved" only once Power Control is read holding it; otherwise "Not confirmed yet: power." or "Not applied: power." (existing texts) |
| Optimize's button | also off for the moment a new FPS target takes to save |
| Choosing another priority | graphics waiting for the close stay until then: they're written only if you go back to theirs |

## Not built: two answers instead of one

Today one chip says everything ("Applied · not checked", "Optimized", "Goal not reached"). The data now tells apart
`state.install` (how much is in place) and `perf.proof` (whether it works). The proposal:

1. **The chip keeps being the state**; the line under it says both: "In place: graphics, power and FPS. Proven: two
   sessions so far, and one stuttered".
2. **"Unstable"** as its own state, or as that line only? Today such a game stays "Applied · not checked".
3. **An improvement on something verified**: "It works at 60 FPS. It could look better", without losing the green.
4. **"No other option tried works better"** only for alternatives that were really tried (blocks 06 and 07).
5. **What was dropped**: a line when something waiting was no longer wanted, instead of just offering today's.
