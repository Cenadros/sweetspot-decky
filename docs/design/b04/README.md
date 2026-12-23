# Block 04 · One proposal to show, apply and check: technical design

**Status: step 1 started.** `recommendation.power()` exists with its tests; nothing reads it yet, and no screen changes. What
today's code decides is pinned by
`tests/frontend/recommendation-today.test.ts`, that runs the panel's own expressions.

## Today: the watts are decided twice

| Who | From what | Where |
|---|---|---|
| Backend | the profile's watts for the goal, scaled to the FPS target, then what was learned or estimated here (block 03) | `_load_profile`, `_apply_tune` |
| Panel | the backend's if learned; else the old lab's best; else Power Control's own limit if it was measured with it; else the lower of the profile's and Power Control's suggestion | `labFor`, `keepMine`, `recTdp` in `src/index.tsx` |

The backend learns the panel's answer only as an observation (`obs.power.recommended`), so:

1. With the panel never opened, the state, the label and the list have no recommended watts to compare.
2. The optimal table and the profile's watts may differ from what Optimize writes.
3. An old lab result (`lab.json`) wins over the profile with only its FPS target checked: it doesn't say its screen, resolution
   nor charger, that block 03 asks of everything else.
4. Power Control's suggestion lowers the watts for Battery and Balanced, with no session of SweetSpot's behind: it spends
   margin nobody verified. Block 03 doesn't let learning do that.

## The function

`py_modules/advisor/recommendation.py`, pure (no files, no console):

```
propose(ctx, caps, now, prefs, evidence) -> {
  "id":     fingerprint of everything below (replaces _proposal and "w"),
  "ctx":    goal, exact FPS, screen, resolution, charger, version,
  "parts":  {"graphics" | "power" | "fps_limit": {"value", "now", "differs", "source", "why", "confidence",
                                                   "blocked": why not | None, "needs": "close" | "open" | None}},
  "disagree": [{"part", "source", "value"}]   what other sources said, and lost
}
```

- `evidence`: what was learned here (`_tune_get`, with "inherited"), what's proven (`proofs.like`), the old lab, Power
  Control's measurement. The panel only sends what it alone sees (Power Control's limit, its Auto-TDP, its suggestion).
- `source`, first that has a value: `player` (own values, captures) · `local` (learned here) · `estimate` (block 03) ·
  `profile` · `device`. Another plugin's or the player's limit isn't written over: it's `blocked`, and shown.
- `confidence`: `proven` (verified as it's played now) · `learned` · `estimated` · `reference`.

## Steps, each on its own

1. **Side by side, read only**: the backend computes it and compares it with the panel's answer (`obs`). Differences go to
   the log, with no game names. Nothing is shown nor written from it.
2. The table, the preview, the operation and the check after it all take their values from `parts`.
3. `id` replaces `seen`, `target` and `w` in what's accepted (`O.Asked`), so there's one way to be out of date.
4. `recTdp`, `labFor` and `keepMine` go.

`main.py` keeps its Decky methods and their answers all along. Moving sessions and storage out of it, and splitting the panel,
come after, without mixing them with a change of what's recommended.

## Decided by the owner (23 December 2026)

1. **The old lab's results are only an estimate**, at their own FPS target.
2. **Power Control's suggestion to lower the watts only informs**: it's margin nobody verified, so it isn't applied.
3. **The player's own limit is always respected**, measured or not.

## What the third one needs, and isn't there yet

A limit in Power Control's profile of the game may be the player's or the one SweetSpot left with an earlier Optimize, and
nothing says which. Taken as the player's, SweetSpot would never improve its own; taken as SweetSpot's, it would write over the
player's. So:

- SweetSpot notes what it left there once it's read back (`{"watts", "fps"}`, per game), and it's its own only while that's what
  Power Control still holds. Any other value is the player's from then on.
- **One from before that note is the player's**: nobody's limit is written over on a guess. Those games stop being offered a
  power change until the player removes that limit or asks SweetSpot to take it over.
- That way of handing it over is a new thing on screen: **a proposal to be drawn and approved, not built**. Until then, removing
  it in Power Control does it. With the limit equal to what's recommended there's nothing to hand over.

## Tests

- `tests/recommendation_cases.json`: made-up cases with what each source says and what should win. Now it pins the panel's
  answers of today ("today"); "proposed" is what this design would answer, to be confirmed with the decisions above.
- To add with step 1: the same cases through `propose()`; without Power Control, with it fixed and with Auto-TDP; each value
  shown is the one written or says why not; the proposal changing between accepting and writing.
