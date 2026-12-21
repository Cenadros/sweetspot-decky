# U2.1 · the Measure tab as built (bench screenshots)

**These are screenshots of the implemented interface, not design mockups** (the approved mockups are in
docs/design/u2, revision 3). They were taken outside Steam, in a headless browser, with:

- the plugin's own client code and CSS for the tab (`MeasureTab` in src/index.tsx, src/measure.ts), compiled from this
  branch;
- stand-ins for Decky's components (`DialogButton`, `Focusable`, `Spinner`) and a minimal React, so buttons look like
  plain grey buttons and the white one is the element with gamepad focus;
- the answers of the real backend (`get_sessions`, `energy_evidence`) on a simulated ROG Ally X with fictional games
  (tests/clean_env.py, `measure_view`), so numbers, dates and reasons are the backend's.

What they don't show: the panel header and tabs above Measure, Steam's own fonts and focus animation, and the gamepad
B button (handled by Decky's `onCancelButton`, not verifiable here). Validating on the console (Ally X and Steam
Deck) is still pending.

| # | Case |
|---|---|
| 01 | clean install, no sessions |
| 02 | graphics read: summary, one comparison at two limits, compact history with warnings |
| 03 | the comparison's detail (A) |
| 04 | a game without a profile, comparable sessions only at one limit |
| 05 | a non-Steam shortcut without APU watts |
| 06 | a session's detail: plugged in for a while |
| 07 | a history-only session's detail |
| 08 | while playing, minute 3: no APU value before minute 4 |
| 09 | comparisons can't be loaded: retry |
| 10 | Measure can't be loaded: retry |
| 11 | loading |
| 12 | sessions from older versions, one below the target |
| 13 | an older session's detail |
| 14–15 | the same in English |
| 16 | a refresh of the sessions failed: the last ones kept, marked, the session being played not shown, retry |
| 17 | a refresh of the comparisons failed: those matching this history kept, marked, retry |
