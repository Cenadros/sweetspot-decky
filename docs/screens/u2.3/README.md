# U2.3 · comparing two power limits as built (bench screenshots)

**These are screenshots of the implemented interface, not design mockups** (the approved mockups are in
docs/design/u2, revision 3, screens 10–23). They were taken outside Steam, in a headless browser, with:

- the plugin's own client code and CSS (src/trialui.tsx, src/trial.ts, `MeasureTab` in src/index.tsx), compiled
  from this branch;
- stand-ins for Decky's components (`DialogButton`, `Focusable`, `ConfirmModal`, `Dropdown`, `TextField`) and a
  minimal React, so buttons, the modal frame, the dropdown (‹ 12 W ›) and the text field are plain look-alikes; the
  white button or the white-framed box is the element with gamepad focus;
- a stand-in for the panel header (game initials, name, chip and line) and the tab bar: in the plugin they are the
  panel's own, with the trial's chip and line on the Measure tab;
- trial answers (`trial_get`) built in the shape the engine gives them (the same shape the contract test checks
  against the simulated engine, tests/frontend/fixtures/trial_views.json), on a fictional game, Lumen Drift
  (graphics SweetSpot can't read, low confidence), and a clean install (Measure has no sessions yet, hence the empty
  summary under each card).

What they don't show: Steam's real modal, dropdown and text field, Steam's fonts and focus animation, the gamepad B
button, and the toasts. Validating on the console (Ally X and Steam Deck) is still pending.

| # | Case |
|---|---|
| 10 | what it is, before starting (modal) |
| 11 | prepare session 1: scene name, second limit, the one confirmation (modal; the button stays disabled until ticked) |
| 11b | the entry in Measure, no trial yet |
| 11c | session 1 prepared, game closed |
| 12 | session 1 being played, limit checked, valid time 3 of 10 |
| 12b | session 1 didn't count (under 10 valid minutes): prepare it again |
| 13 | prepare session 2, the second limit configurable |
| 13b | session 2's confirmation for graphics SweetSpot can't read (modal) |
| 13c | session 2 prepared (the original read at launch, no value promised before) |
| 13d | the last launch of session 2 was skipped (an FPS limit still pending): the reason first |
| 14 | the second limit pending Steam's confirmation |
| 15 | session 2 at the confirmed lower limit, valid time 2 of 10 |
| 15b | session 2 in the manual variant (Panel de Control): only the limit seen, nothing put back |
| 15c | session 2 after the limit moved while measuring: it no longer counts, the value is respected, read before any restore |
| 15d | cancelling a manual session 2 (Panel de Control): no restore promised, put back the limit and Auto-TDP (modal) |
| 15e | the same with a Steam profile SweetSpot doesn't keep, in English (modal) |
| 13e | no lower second limit (session 1 at the Steam Deck's 3 W): only a way out and how to compare instead |
| 13f | the same in the manual variant (Steam), after a session 2 that wasn't lower: a way out and the reminder kept |
| 16c | restore after cancelling session 2: it doesn't count, the restore is told apart |
| 16 | restore pending: not announced before it is read back |
| 16b | restore waiting while Panel de Control controls the power: the manual way out |
| 17 | restore when the game opens: not a failure |
| 18 | restore refused: original, current, retry, keep, set it yourself |
| 18b | automatic retries stopped after 3 refusals, current value unreadable |
| 19 | after a power-off mid session 2: the limit checked on the way back, repeat session 2 or not now |
| 19b | the same, with a value the player set since: kept as theirs |
| 20 | the result, low confidence, numbers first |
| 20b | ended without a result (the game was updated before session 2) |
| 21 | session 2 discarded (charger plugged in one session only): repeat only session 2 |
| 22 | not available: no APU power data |
| 23 | power controlled by Panel de Control: the player sets the limit, SweetSpot measures |
| 23b | a Steam profile SweetSpot doesn't keep: the player sets the limit in Steam |
| 24–26 | English: session 2, the result, a refused restore |
