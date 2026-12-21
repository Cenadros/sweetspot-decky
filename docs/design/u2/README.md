# U2 screens: comparing two power limits and evidence in Measure (revision 3)

Mockups for [docs/EVIDENCE.md](../../EVIDENCE.md), in the panel's Spanish UI, fictional games. They are images of
the design canvas (page "U2 · rev. 3") so reviewers don't need access to it. Design only: none of this is in the
plugin yet, and the comparison's temporary limit needs backend work first (EVIDENCE.md, "Comparing two power
limits").

Fictional games: Hollow Lands (graphics SweetSpot reads), Lumen Drift (no profile, graphics it can't read), Nimbus
Run (clean install), Old Tracks (non-Steam shortcut, no power data).

| # | Screen | Case |
|---|---|---|
| 01 | [Measure, clean install](01-measure-empty.png) | no sessions |
| 02 | [Measure: summary, comparison, history](02-measure-summary-comparison-history.png) | readable graphics; coverage FPS 3 · power 2; one comparison in one line; compact history with warnings |
| 03 | [Comparison detail](03-measure-comparison-detail.png) | high confidence, both sessions identified |
| 04 | [Measure, no profile](04-measure-no-profile-unreadable-graphics.png) | unreadable graphics, no comparisons, the optional action |
| 05 | [Measure, shortcut without power data](05-measure-shortcut-no-power-data.png) | FPS only |
| 06 | [Session detail](06-measure-session-detail.png) | valid measurement and target reached on separate lines; each use with reason and next step |
| 07 | [Session detail, history only](07-measure-session-history-only.png) | two FPS limits |
| 08 | [Measure while playing, minute 3](08-measure-in-progress.png) | no APU value before minute 4 |
| 09 | [Measure, comparisons can't be loaded](09-measure-error.png) | error |
| 10 | [Compare two limits: what it is](10-compare-what-it-is.png) | explained before starting |
| 11 | [Prepare session 1](11-compare-prepare-session-1.png) | optional name, one confirmation, second limit with the D-pad, when time counts |
| 12 | [Session 1](12-compare-session-1.png) | the player's limit, 10-minute notice |
| 13 | [Prepare session 2](13-compare-prepare-session-2.png) | what arms it; opening the game without arming it |
| 14 | [Limit pending](14-compare-limit-pending.png) | original saved, nothing counts yet |
| 15 | [Session 2 active](15-compare-session-2-active.png) | 12 W confirmed, only this game |
| 16 | [Restore pending](16-compare-restore-pending.png) | not announced before Steam confirms |
| 17 | [Restore failed](17-compare-restore-failed.png) | original, current, retry, set it yourself |
| 18 | [After an unexpected power-off](18-compare-after-power-off.png) | resolved at start, confirmed |
| 19 | [Result](19-compare-result-low-confidence.png) | numeric summary first; limit set vs power measured; what the player confirmed |
| 20 | [Session 2 discarded](20-compare-repeat-session-2.png) | repeat only session 2 while session 1 holds |
| 21 | [No power data](21-compare-unavailable-no-power-data.png) | not offered |
| 22 | [Power owned by Panel de Control](22-compare-power-by-panel-de-control.png) | the player acts, SweetSpot measures; reminder to put back limit and Auto-TDP |
| 23 | [Reference](23-reference-reasons-confidence.png) | every `evidence.py` reason, as the player sees it, what it rules out and the next step; confidence |

## Rules

- **Measure** reads in this order: summary (target, FPS, APU power, how many sessions give FPS and power), observed
  differences (one line each, A opens the comparison), compact history (one row per session: date, FPS, APU watts
  if known, a warning with icon and text when needed, A opens the detail). Why a session serves or not is only in its
  detail, with the next step.
- **Valid measurement ≠ target reached.** A session's FPS is the median of its samples (from minute 4); reached means
  97 % of the target or more (the current margin); the summary counts both apart.
- **Timing as the backend does it:** no APU value before minute 4; a session is saved from 5 minutes with 5 FPS
  readings; energy needs 10 APU readings; a comparison session needs 10 minutes, counted from the game's launch
  (session 1) or from the lower limit's confirmation (session 2).
- **Comparisons are observations:** numeric summary first, limit set and power measured on separate rows, both
  sessions identified, no battery-life extrapolation, no cause, no "best", no advice. High confidence = everything
  SweetSpot can check matched; it doesn't guarantee the scene asked the same of the APU. Low confidence says what the
  player confirmed.
- **The temporary limit** is never announced as restored before Steam confirms it; later changes by the player or
  other plugins are respected; failures show the original value, the current one if known, a retry and how to set
  it by hand. It only affects that game.
- Focus in white, warnings with icon and text (never color alone), numbers kept with their units, disabled buttons
  look disabled. Outside the modals, Steam's own button hints apply (A select, B back).

## Blind reviews

Revision 2 came from a first blind review. Revision 3 follows Codex's review of revision 2, then a second blind
review (a new player with a gamepad) whose changes are in: "valid measurement" and "target reached" on separate
lines; no "back to 15 W" before it is confirmed ("pido volver", "compruebo"); the restore-pending screen with a way
out; the power-off screen shows only the real case and "Ahora no"; the selectable second limit in the explanation;
no progress bars contradicting minutes; "start again" explained instead of offered next to "repeat"; the comparison
in Measure folded to one line so the history fits; larger small print; numbers never split from their unit.

## Open decisions (owner)

1. Second limit offered by default: 12 W from 15 W (step of 3 W) or the device's step below the current limit.
2. Whether "Comparar dos límites de potencia" also appears for games whose graphics SweetSpot reads (today: only
   where it can't, since those already get high-confidence comparisons from normal play).
3. Session 1 kept until the game updates or its target/FPS limit changes, or also expiring after N days.
4. Restore retry limit: on every launch until confirmed (proposed), or give up after N attempts and leave a notice.
