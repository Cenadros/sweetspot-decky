# U2 screens: controlled trial and evidence in Measure (revision 2)

Mockups for [docs/EVIDENCE.md](../../EVIDENCE.md), in the panel's Spanish UI, fictional games. They are images of
the design canvas (page "U2 · ensayo controlado y evidencias") so reviewers don't need access to it. Design only:
none of this is in the plugin yet.

Fictional games: Hollow Lands (graphics SweetSpot reads), Lumen Drift (no profile, graphics it can't read), Nimbus
Run (clean install, no sessions), Old Tracks (non-Steam shortcut, no power readings).

| # | Screen | Case |
|---|---|---|
| 01 | [Measure, clean install](01-measure-empty.png) | no sessions yet |
| 02 | [Measure, readable graphics](02-measure-readable-graphics-high-confidence.png) | high-confidence comparison; a session plugged in mid-game; a session at two FPS limits (counts for nothing) |
| 03 | [Measure, unreadable graphics](03-measure-unreadable-graphics.png) | no profile; energy can't be compared; the optional trial offered |
| 04 | [Measure, shortcut without power readings](04-measure-shortcut-no-watts.png) | FPS only; no watts, no hours |
| 05 | [Session detail](05-measure-session-detail.png) | each use with its reason and what to do |
| 06 | [Measure while playing](06-measure-in-progress.png) | session not counted yet; plugin restarted mid-session |
| 07 | [Measure, evidence can't be loaded](07-measure-error.png) | error; nothing changed, sessions kept |
| 08 | [Trial setup (Decky modal)](08-trial-setup.png) | one confirmation, optional scene name, second limit chosen with the D-pad |
| 09 | [Trial, session 1](09-trial-session-1.png) | in progress, notice at 10 minutes |
| 10 | [Trial, between sessions](10-trial-between-sessions.png) | session 1 kept; limit stays until the game opens again |
| 11 | [Trial result](11-trial-result-low-confidence.png) | low confidence, observation only, limit back |
| 12 | [Trial session discarded](12-trial-session-discarded.png) | charger plugged in; repeat session 2 |
| 13 | [Trial unavailable](13-trial-unavailable-no-watts.png) | no power readings |
| 14 | [Trial with power owned by another plugin](14-trial-power-by-another-plugin.png) | Panel de Control: the player sets the limit |
| 15 | [Reference](15-reference-reasons-confidence.png) | why a session doesn't serve, what to do; high vs low confidence |

## Rules the screens follow

- Each session says in one line what it serves for: checking FPS (the measurement is valid, whether or not it reached
  the target), comparing energy (with another session) and learning graphics. Each "no" gives the reason in plain
  words and what the player can do. A session played at two FPS limits serves for nothing and leaves Measure's
  averages, and says so.
- The power limit and the watts spent are always told apart ("Límite de potencia 15 W", "Gastó (media) 14,2 W").
- Every comparison carries "observación" on top and explains its confidence in place: high when SweetSpot reads the
  graphics and the whole context matched; low in a controlled trial, where the player confirms scene and settings.
  No comparison changes anything, and none is worded as advice (no "use 12 W", no "try 10 W").
- The trial is voluntary and can be cancelled at any time: one confirmation, the scene name is optional, SweetSpot
  sets the lower limit only during session 2, warns at 10 minutes, and puts the player's limit back when the game
  closes, on cancel, if another game opens or if the console turns off. With power owned by Panel de Control, the
  player sets the limit there; without power readings the trial isn't offered.
- Native Decky navigation: focusable rows and buttons (focus shown in white), the setup as a Decky modal, A to
  select, left/right to change the limit, B to go back.

## Blind review (a player who just installed SweetSpot)

Changes made from it in revision 2: "cuenta / no cuenta / no aplica" badges replaced by one "Sirve para…" line;
limit and watts spent separated; the observation tag on top of every comparison and no advice-like wording;
internal jargon removed ("fases 01 a 03"), Auto-TDP explained; "3 de 4 partidas · 53 min en total" with the reason;
the trial simplified (one checkbox, optional scene, 10-minute notice, what happens to the limit if the player
leaves); the trial badge after session 1 fixed; the Panel de Control case moved to its own screen; the detail
screen's battery line explained.

Kept on purpose: the U1 state chips ("Aplicado · sin comprobar", priorities), already approved in U1.
