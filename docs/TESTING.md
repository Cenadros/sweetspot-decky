# Test plan — SweetSpot (Dec 14, 2026)

Status: ⬜ pending · ✅ OK · ❌ failure (with note) · ➖ not applicable

## Available games and what each one covers

| Game | Profile | Graphics | Useful for testing |
|---|---|---|---|
| Fields of Mistria (2142790) | automatic (learned) | ✓ 2 files | Light and fast: lab, sessions, warnings, Steam limit, crashes |
| Forza Horizon 6 (2483190) | bundled, measured | ✓ 22 settings | Demanding game: sessions, Steam limit 60 in-game, FPS warning |
| STAR WARS: Galactic Racer (4078430) | bundled (Unreal) | ✓ 32 settings | Unreal; measure Balanced at 45 FPS |
| STAR WARS Episode I Racer (808910) | bundled | ✓ 5 settings | Old game, very low TDP (7–10 W) |
| Moonlighter 2 (non-Steam) | researched with AI | ✓ 1 setting | AI-made profile |
| Diablo IV (Battle.net, non-Steam) | bundled | ✓ 28 settings | Needs your Battle.net login → you play it |
| Diablo IV (Steam) | bundled | no file | Proton/TDP only |
| NFS Hot Pursuit R., REPLACED, Spider-Man R., Metro 2033 R. | bundled | no file | Optimize without graphics: Proton + TDP. Not launch options: no bundled profile recommends any (see "Launch options") |
| BALL x PIT (2062430) | none | — | Unknown game: what it shows, learning settings |

## Automated: every backend test

`python3 scripts/run_tests.py`, from the repository's folder, runs every `tests/test_*.py` once, each in its own process and with its own temporary
folder. It's what "Check" runs on each pull request and on `main`, with Python 3.11 and with 3.14. A new file needs nothing: the
list is what `tests/test_*.py` gives. One file alone is still `python3 tests/test_x.py`.

- Order: first the eight that check how long something takes, one by one with nothing beside them (`ALONE` in the script); then the rest, two at a
  time (`--jobs N`). A new test that measures real time goes in `ALONE`. With `SWEETSPOT_FIXTURES` set, all go one by one.
- Failures: a file that fails doesn't stop the others. What each one said is shown whole when it ends, and all that failed are named again at the
  end, with how they ended. The exit code is 0 only if every file ran once and ended with 0. It's 1 if any failed or was killed, if there
  are no files, if one of `ALONE` isn't there (nothing runs then) or if a file appeared meanwhile.
- Stopped with SIGINT or SIGTERM, it begins nothing else, ends what it had started, shows what that had said and ends with 1.

`python3 tests/test_run_tests.py` checks all this with made-up files. The beta and release workflows still run the files one by one and stop at the
first that fails.

## Automated: clean install

`python3 tests/test_clean_install.py` runs SweetSpot's backend against fictional games on a simulated ROG Ally X and
Steam Deck LCD, without bundled profiles, with them, and with the data of an earlier run. No network, no Power Control,
no Claude Code, no subprocess; everything in temporary directories (tests/clean_env.py). Required behaviour is marked
`ok`; defects reproduced at 0.1.6 are reported as `KNOWN [block]` until fixed (then the run fails with `FIXED`, and the
test becomes a requirement; any other exception is an error). `python3 tests/test_filesafe.py` covers which file is
the game's own (templates, copies, directory order) and writing several files all or nothing. `python3 tests/test_installs.py`
covers native games without a prefix, decoys and links, shortcuts and which bundled profile they may use (docs/design/u4). `python3 tests/test_local_names.py`
covers settings files, copies and saved games named in other languages. Findings: docs/AUDITORIA_INSTALACION_LIMPIA.es.md, "Verificación en consola".

## Automated: the performance verdict (block 01)

`python3 tests/test_performance.py` checks the pure module at 30, 40, 45, 60, 90 and 120 FPS: every threshold exactly at
its edge and just under, empty and broken readings, two readers, sleeping, changes while playing. `tests/test_learn.py`
covers what the votes decide, and `tests/test_clean_install.py` ("block01" in `tests/clean_env.py`) the same through the
whole plugin on a game without a profile. No game, no process and no real data.

## Block 01: physical validation (pending)

Nothing here has run on a device. Each row needs the owner's authorisation, the CSV template
(docs/validacion_optimizacion.csv.example) and two sessions at least.

| # | What | How | Holds if |
|---|---|---|---|
| P1 | The slowest half-second is comparable between runs | The same scene twice, nothing changed, gamescope's reader | both sessions' `low` within 10 % of each other |
| P2 | A good session is `met` | A game known to hold its target, 15 min past the menus | `met` twice; the state turns "Optimized" |
| P3 | A stutter is seen, not made up | A scene that stutters to the eye, and one that doesn't | `unstable` only in the first |
| P4 | A loading screen or a fast travel doesn't sink a good session | 20 min with several | still `met`; note `poor` and `low` |
| P5 | Fewer watts that don't hold come back | Accept the saving, play twice where it doesn't hold | the limit goes back, and isn't offered again |
| P6 | Suspending mid-game | Suspend 10 min, play 10 more | the minute after waking left out; a verdict with what's left |
| P7 | Power Control's reader | gamescope's reader unavailable | `reached` at most; nothing spent |
| P8 | Cost of the readings | with and without the plugin | no difference beyond noise |
| P9 | Steam Deck LCD at 30 and 40 | as P2 | its own results; none taken from the Ally X |

## Block 02: applying

`node --experimental-strip-types tests/frontend/optimize.test.ts` drives what Optimize does with fakes: each part failing,
sent and never confirmed, exceptions, two quick presses, another game, out of date, trying only what's left.
`tests/frontend/steamperf.test.ts` checks what reaches Steam's profile, with a made-up SteamClient. `tests/frontend/pdc.test.ts`
drives the real Power Control adapter on a made-up DeckyBackend. "block02" in
`tests/clean_env.py` does the same for what waits in the backend, with the plugin started again.

### Block 02: physical validation (pending)

Nothing here has run on a device. Each row needs the owner's authorisation.

| # | What | Holds if |
|---|---|---|
| Q1 | Optimize with the game closed, then open it | graphics written at once; both limits only after the launch, and the panel says so before and after |
| Q2 | Optimize with the game open (Steam's power) | power and FPS say applied only once Steam's own menu shows them |
| Q3 | The same with Power Control, fixed and with Auto-TDP | read back from Power Control; its menu shows the same |
| Q4 | Optimize with the game open, change priority, close | the file isn't written; back to the priority before closing, it is |
| Q5 | Optimize with the game closed, change priority, open | the limits aren't handed over; the game keeps the ones it had |
| Q6 | Move the FPS target and press Optimize at once | it waits for the new one |
| Q7 | Restore after an Optimize | the file byte for byte, and SweetSpot's FPS limit gone. The power limit stays, as it always has |
| Q8 | Press A twice quickly; go to another game meanwhile | one operation; its result names its own game |
| Q9 | The gamepad through panel and library, in both languages | nothing unreachable, every text whole |

## Block 04: one proposal

`tests/test_recommendation.py` checks who decides, and writes the cases `tests/frontend/power.test.ts` shows and writes from;
"block04" in `tests/clean_env.py` does the whole way in the backend, with a made-up Power Control and without it.
`tests/test_same_proposal.py` takes a graphics value the player edited, automatic values and learned ones through Steam's power, the helper, and
Power Control with a fixed limit and with Auto-TDP, with limits of SweetSpot's, of the player's and none, and keeps what the backend answered in
`tests/frontend/fixtures/same_proposal.json` (made again with `SWEETSPOT_FIXTURES=1`); `tests/frontend/same_proposal.test.ts` reads it with the
panel's own code. The panel still works out by itself whether the power limit and the FPS limit are to be written (Power Control's, from a look
fresher than the backend's), and both are checked there against what the backend offers. The Automatic FPS are only the backend's. Not compared
there: the refresh rate the panel announces, and a target kept above the screen's rate.

What the panel says of the state by itself, when the backend's evaluation isn't there or is of another game, priority or target, is
`tests/frontend/panel_state.test.ts`'s: the header, the graphics' and the limits' cards and the figures, drawn with the panel's own lines in both
languages, from the backend's answers `tests/test_panel_state.py` keeps in `tests/frontend/fixtures/panel_state.json` (verified, missed, missed
after other sessions at another target, only applied, waiting for the game to open, something left to change, only measured), and the power limit's row with
`same_proposal.json`'s (Power Control's, the helper's and the player's limits, the game open or closed). Without the evaluation of what's on screen no game is told there as applied or held, nor
any limit as there but the player's own; the graphics' table does say what's optimal, as it's compared with the game's own file. The game list
and the library button are `tests/frontend/library.test.ts`'s, with `tests/test_library_state.py`'s answers: without the evaluation, "Not checked".

`tests/frontend/attempts.test.ts` has what can be pressed meanwhile, with the panel's own lines and a clock of its own: while the evaluation is of another
priority, target or game, Optimize is off and its tab has no mark. Optimize, "Lower to N FPS", the priority and the FPS slider begin nothing for a game that isn't
on screen any more, for what a shortcut opened before, or once Steam is on another game; what had begun ends, for its own. With no game in Steam (closed, back
at Home) they work, and what comes is shown for the game that's still drawn.

What's kept there is `tests/frontend/loads.test.ts`'s: it runs the first part of the panel as it's written, over a made-up backend that notes the panel's state, what
it sees and the mark "new" (`tests/test_look_keeps.py` checks with the real one what each call keeps). At Home only the player's picks are looked at. What was read there is
read anew once the game's page is open again, and so are the watts that were being read as it went by: also if it's at Home again meanwhile, or another owner's by then. With the
menu open, coming back is seen though nothing's drawn as it happens: the panel looks at which game Steam has every second and a half, and asks for that reading once, and
not again if it fails. With the menu closed it's read as it's opened, with one load: if that one fails, what was on screen stays, nothing's sent, and opening
the menu again asks once more. What may go unseen is another thing: going to Home and back between two of those looks, with nothing
drawn there, while the watts were being read. Not covered: how long Steam gives no game as one opens or closes, and whether its slider stays where it was left when a move isn't taken. Only a console can tell.

### Block 04: physical validation (pending)

| | What | Expected |
|---|---|---|
| R0 | First Optimize of a game with Steam's power, "Use per-game profile" off | Steam turns it on and says so within 5 s, and only then are the limits written. **If it never says so, SweetSpot writes nothing**: do this one first |
| R0a | The same on a console where Steam's power limit has never been used | written too: Steam may not list a setting that was never touched |
| R0b | The same with a power limit set before in that game's own profile, and the profile off | SweetSpot sees it when Steam loads it and doesn't write over it |
| R0c | The same with a general power limit set in Steam | the FPS limit is written; the power is left alone and it says why, until that limit is removed in the game's profile |
| R1 | Suspend and resume with a game open and SweetSpot's limits on | they stay: Steam doesn't report the game's profile as off for more than 3 s |
| R2 | Close the game, with those limits | the same |
| R3 | Move Steam's power slider in the game's own profile, then in everybody's | the first is the player's and isn't written over; the second isn't this game's |
| R4 | Turn "Use per-game profile" off with the game open, and Optimize again | the limits are forgotten; the new ones land in the game's profile, and another game's stay as they were. Note which values come back with it |
| R4b | The same with SweetSpot off while it's turned off: open the game and press Optimize | the same |
| R5 | A limit set in Power Control before SweetSpot, and one SweetSpot leaves | only the second is changed later |
| R6 | Optimize unplugged above what the console takes (25 of 30 W) | still SweetSpot's, and offered again plugged in |
| R7 | Second Optimize with the game closed, Power Control on, and open it | written once, said once, and nothing left waiting |

## Block 05: the first FPS and watts

`tests/test_firstguess.py` checks the numbers; "block05" in `tests/clean_env.py` goes through the backend with made-up games: 30, 40, 60 and
90 FPS, what an earlier version left, watts that can't be the console's in every place they're kept, and a device nobody knows.
`tests/test_graphics_start.py` and "graphics_start" do the same for how the image is drawn, the
graphics to start with and frame generation.

### Block 05: physical validation (pending)

| | What | Expected |
|---|---|---|
| S1 | Update with a game optimized in Quality with Automatic FPS | same target, same limits, same state, and nothing to optimize again |
| S2 | The same, with a limit accepted and the game not opened yet | it's written when the game opens |
| S3 | A game with a profile, never optimized, in Quality | Automatic says the reference's FPS, and Optimize sets that limit |
| S4 | Its Battery at 40 FPS | the watts are an estimate and it says from what; whether they hold 40 is what's to be measured |
| S5 | A game with a lighter priority measured at 60, never optimized in Quality, at 60 FPS | it says it starts from that one's graphics and watts, and Optimize writes them |
| S6 | A game with frame generation, played with it off, on and in "Auto" | only the first may verify; the other two show their FPS and say why not |

## Launch options

None of the 9 bundled profiles recommends launch options, so none of the games above can try them: only a profile of the player's own can, for now. A6 below
stays as it was written, and what it can check is Proton.

`tests/frontend/restore.test.ts` covers applying them and "Restore my original options" with doubles: the panel's own lines, a made-up Steam and backend, and in
part a simulated clock. `tests/test_late_clicks.py` has the backend's copy. What they hold to:

- An option goes with its value, and each DLL of `WINEDLLOVERRIDES` on its own. What the player, or another plugin, has or adds later stays. What only a shell can
  read, or can't be told apart, isn't touched, and it's said.
- The copy of the original ones, also when there were none, goes only once Steam has been seen with them, and only that very copy. On an error, no answer,
  another game, or something left that wasn't the player's, it stays.
- What Steam says counts only if the game's watcher and the press itself both say it, and what was asked for before has been seen. Until then nothing is
  written, not even the same again.
- Once the plugin has been unloaded, a button kept from before does nothing.

Known limits: if Steam never shows what was asked for, or the watcher stops hearing, that game's two buttons change nothing until the plugin is loaded again,
which also forgets that a change was still to be seen. If
the copy can't be told apart or something was added since, it stays, and the panel has no way to discard it. If the backend takes over 5 s to keep the copy, there may
be one though nothing was written.

### Launch options: physical validation (pending)

None of these has been done. They need a profile of one's own that recommends some, and a game whose options may be changed.

| | What | Expected |
|---|---|---|
| L1 | A game with no launch options: Apply, then Restore | both are done. **If the panel says they couldn't be read, Steam leaves the field out when there are none**: do this one first |
| L2 | A game with its own, with quotes and variables: Apply, then Restore | what Steam shows at the end is what there was |
| L3 | How long Steam takes to show a change, and whether each listener hears its notices in order | well under 5 s, and never an old one after a new one |
| L4 | Change them by hand in Steam between Apply and Restore | what was put by hand stays, and it's said that they aren't the same as the original ones |
| L5 | Restart Steam and the console between Apply and Restore | the copy is still there and they're put back |
| L6 | Load the plugin again with a change still to be confirmed | the buttons work, and nothing is said to be restored that isn't |
| L7 | The same on the Steam Deck | the same |

## A. Without opening games (I do these)
| # | Test | Games | Status |
|---|---|---|---|
| A1 | The panel opens without errors in all 4 tabs | all (12) | ✅ no errors. Fixed: when switching games, Panel data from the previous game showed for a few seconds. Diablo IV (Steam) ➖: Steam doesn't have it in the library |
| A2 | Readable texts: no "Level N", no internal keys, no undefined/NaN | all | ✅ after fixing: decimals with comma, "Preset 8" → "Custom", Ep I Racer no longer says "set it in Steam" |
| A3 | "What do you want? / Can it be done?" gives an answer consistent with what was measured | Forza, GR, Mistria | ✅ Forza "Yes, Balanced 25 W"; GR/Ep I "Don't know yet, measure the one you have" |
| A4 | Optimize: the dialog states exactly what it is going to change | NFS, Metro, Ep I Racer | ✅ (added: it also mentions the FPS limit) |
| A5 | Apply graphics → backup → "Undo" leaves the file identical | Ep I Racer | ✅ same hash. "Restore" now also removes the FPS limit |
| A6 | Recommended Proton and launch options are applied and show up in Steam | games without a file | ⏸ only NFS would change (GE-Proton10-34 → Experimental): waiting for your permission |
| A7 | Pending TDP: saved and sent to Panel when the game opens | Ep I Racer | ✅ 8 W in Panel at launch |
| A8 | Controller navigation (D-pad/A) in all 4 tabs and in the chips | GR | ✅ everything reachable (detail: moving down focuses "30", not the selected one) |
| A9 | Game without a profile (BALL x PIT): what it offers, no errors | BALL x PIT | ✅ no errors. Improvement noted: "What do you want?" also in games without a file (TDP + limit) |
| A10 | Research with AI | — | ➖ already tested with Moonlighter 2; not repeating it to avoid using up your quota |

## B. With the game open (I do these with your permission to use the console)
| # | Test | Game | Status |
|---|---|---|---|
| B1 | On open: pending TDP applied, check "the game kept the settings" | Ep I Racer | ✅ 8 W sent; "5/5 settings kept" |
| B2 | "Find minimum TDP" lab and its result feeding into "Can it be done?" | Forza | ✅ the lab result (Battery 17 W) shows up as "Lower power" and, when asking for 3 h, as the main proposal |
| B3 | Session log ≥5 min with FPS | Forza | ✅ 15 min logged with FPS, W and temperature (deleted afterwards: it had 4 min forced to 10 W) |
| B4 | In-game FPS limit | Mistria, Ep I, Forza | ❌→✅ Steam's does NOT work on the Ally (Steam doesn't manage its screen). Redone with gamescope: Mistria 120 → locked at 45 FPS; set on open and removed on close; accepts any value (40, 45…) |
| B5 | Low FPS warning (forcing low TDP on purpose) | Forza | ✅ "⚠ Forza Horizon 6: Running at 52 FPS (target 60)". It fired too early (a single low sample): it now requires 4 of 6 samples below |
| B6 | Unexpected exit warning and Stability card | Mistria | ➖ already tested on Dec 14 with a simulated crash; no real crashes today |
| B7 | Measure Balanced at 45 FPS → "Yes/No" answer | Galactic Racer | ⏸ your turn: play 5 min with Balanced |
| B8 | Ep I Racer: measure and set the real minimum TDP | Ep I Racer | ⏸ the game didn't accept simulated keys in the menu; menu at 60 FPS with 8 W |

## C. I need you
| # | Test | Status |
|---|---|---|
| C1 | Play on battery (unplugged) for 20–30 min: measured battery life, situation suggestion, hours warning | ⬜ |
| C2 | Diablo IV (Battle.net): apply profile and play for a while (your login) | ⬜ |
| C3 | TV/dock: detect TV and "Quality" suggestion (if you have a dock or cable) | ⬜ |
| C4 | Temperature warning: only appears if it really heats up; I don't force it | ⬜ |

## Final optimization (what we left applied)
| Game | Graphics | TDP (Panel) | FPS limit |
|---|---|---|---|
| Forza Horizon 6 | Balanced | 25 W | 60 |
| Galactic Racer | Balanced (Medium, textures High) | 25 W | 45 |
| Episode I Racer | Balanced | 8 W | 60 |
| Diablo IV (Battle.net) | Balanced | your 17 W (not touched) | 60 |
| Moonlighter 2 | Balanced (AI: in-game limit 300 → 60) | your 17 W (not touched) | 60 |
| REPLACED | no file | 15 W on open | 60 |
| Spider-Man Remastered | no file | 25 W on open | 60 |
| Metro 2033 Redux | no file | 20 W on open | 60 |
| NFS Hot Pursuit R. | — | — | — (pending: change Proton, I'll ask you) |
| Fields of Mistria, BALL x PIT | no changes | — | — |

Finding: "Optimize" replaced a TDP you had already set in Panel with the profile's estimate, even when Panel had measured that yours was enough
(Diablo IV 17 → 22 W, Moonlighter 17 → 15 W). Cancelled and fixed: if you have your own TDP in Panel measured with that profile,
it is kept ("17 W (yours)") and only lowered if Panel saw there is spare power or the lab measured something better.

After the tests:
- "What do you want? / Can it be done?" also in games without a settings file (NFS, REPLACED, Spider-Man, Metro): target, measure,
  and "Apply N W and G FPS limit". Tested on screen; no measured sessions yet.
- Fixed "Applied "undefined"" in those games (panel and library button).
- Final pass: 11 games × 4 tabs with no errors or odd texts.
- NFS: Proton untouched (waiting for your decision).

## Results
Other fixes during testing:
- The profile selection was "inherited" from the previous game (Ep I Racer showed "Battery" because it came from Mistria).
- If a game was applied before the FPS limit existed, the button to set it now shows up (and "Optimize" doesn't say "Optimized" without it).
- When testing with simulated keys, Panel's screensaver takes focus away from the game and it stops reporting FPS (doesn't happen with a real controller).

## Diablo IV: "no FPS data" (Dec 14, 22:00)
- Cause: Panel reads gamescope's focus through a channel (stats.pipe) that Steam also reads; if Steam takes the lines,
  Panel doesn't know which game is running. With Steam games it has a fallback (the game's number); with non-Steam ones (Diablo IV from Battle.net) it doesn't.
  This also explains the intermittent FPS drops we saw with Forza.
- Fix: the plugin asks gamescope for the FPS with the game's number (reusing Panel's reader) when Panel doesn't provide them.
  Tested with Diablo open: ~45 FPS at 17 W.
- Dec 14 22:15: own FPS reader (`fpsprobe.py`) validated in Mistria: 120 FPS with no limit and 45.0 with a 45 limit (same as Panel).
  No-Panel mode tested in Forza: Profile, Power (battery life visible; prompt to set the W by hand) and Measure (sessions yes, lab no).
