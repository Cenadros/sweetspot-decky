# SweetSpot user journey: "optimize this game"

Status: **draft v5 for review** (Dec 16, 2026). Nothing here is implemented yet.
v5 applies the owner's decisions and the feedback of four blind reviews (see [History](#history)).

## Why

The owner sat down with a game and could not tell which steps leave it optimized. A blind review by an agent with no
context, using only the live UI on the ROG Ally X, reached the same verdict: a first-time user would press the most
prominent button and hope. The main findings:

1. **No next step.** The real flow (choose a profile → play 5 min → apply graphics → apply watts with the game open →
   measure → adjust) is spread over four tabs in passive text, and its steps happen at different times (game closed or
   open).
2. **Tabs disagree.** One tab says 20 W and another 26 W for the same profile (the power limit vs. the whole device's
   draw, never labelled). One tab recommends "Battery" while another recommends "Balanced".
3. **"Optimized" is not the whole truth.** The label covers graphics only. A game showed "Optimized" next to an
   "Apply Balanced at 17 W" button, because the watts were never applied.
4. **Several primary buttons per screen**, or a disabled one with no reason.
5. **Dead ends:** the screen with no game, the Measure tab before the first play, and games whose graphics can't be
   edited, which look unsupported even though the FPS limit and watts still work.
6. **Jargon and raw data:** "TDP", file paths, setting values like "1", mixed English and Spanish setting names.

The panel is organized around what each tab can do, not around what the player wants to do. This document defines
the journey first and makes the tabs serve it.

## Words

- **Profile**: one of four bundles: *Battery* (lowest draw), *Balanced*, *Performance* (highest FPS) and *Quality*
  (best graphics). Each has graphics settings, a **power limit in watts** and an **FPS target**. Watts are
  **per device**, because each handheld has its own range:

  | | Battery | Balanced | Performance | Quality |
  |---|---|---|---|---|
  | Steam Deck (3–15 W) | 6 W | 9 W | 15 W | 12 W |
  | ROG Ally X (up to 30 W) | 12 W | 18 W | 25 W | 22 W |

  FPS targets use one **ladder for every device: 30 · 40 · 45 · 60 · 90 · 120**, without the steps above the
  screen's refresh rate (Deck LCD 60 Hz: up to 60; Deck OLED 90 Hz: up to 90; Ally X 120 Hz and faster screens: up to
  120). Manual FPS choices and "Lower FPS" use the same ladder. A profile's target comes from the game's own profile
  when SweetSpot has one; otherwise from this default, based on the screen's top step:

  - **Performance**: the top step.
  - **Balanced** and **Quality**: 60 if the screen goes above 60 Hz, otherwise 40 (they differ in graphics and
    watts, not FPS).
  - **Battery**: 40 if the screen goes above 60 Hz, otherwise 30.

  | Screen | Battery | Balanced | Performance | Quality |
  |---|---|---|---|---|
  | 60 Hz | 30 | 40 | 60 | 40 |
  | 90 Hz | 40 | 60 | 90 | 60 |
  | 120 Hz or more | 40 | 60 | 120 | 60 |

  On screens without variable refresh rate (Deck LCD), only 30 and 60 divide 60 Hz evenly; 40 and 45 may stutter
  unless the refresh rate is lowered to match. To be tested on the Deck (see the test list).

  Watts for devices not listed come from each device's own range. All of these are starting values; measurements
  adjust them per game.

- **Graphics order**, used by "Lower graphics" and "Try better graphics": Battery < Balanced < Quality. Performance
  trades graphics for FPS: lower from Performance goes to Balanced, better goes to Quality.
- **Chosen profile**: the one the player picked for this game. If the player changes its FPS target, battery hours or
  watts, it is shown as "Balanced · custom".
- **FPS limit**: the frame-rate cap set while the game runs; it equals the profile's FPS target.
- **Session**: one play of the game, measured in the background (average FPS, watts, temperature, battery). Only
  sessions of 5 minutes or more count, counted in wall time from launch ("4 of 5 min" means 4 minutes since the game
  opened). The first minutes (menus, loading) are left out of the averages. Time asleep doesn't count.
- **Meets the target**: the session's average FPS is at least 90 % of the FPS target (54 for 60).
- **Graphics settings**: the game's own settings, which SweetSpot edits in its config file while the game is closed.
  For some games this is not possible: **unknown yet** (SweetSpot finds the file after the first play) or **not
  editable** (the game stores them in a format SweetSpot can't change).
- **Lowest-watts test**: an optional in-game test that lowers the watts step by step to find the lowest that still
  meets the target.
- **Proton**: the compatibility layer that runs Windows games on SteamOS; it has versions, and a game may work better
  with another one.
- **Power backend**: whatever SweetSpot uses to set the watts on this device (see [Power](#power-applying-watts-on-every-device)).

## Principles

- **One screen answers "what now?".** The first tab shows the game's state, a step header and **at most one primary
  button**. Everything else is secondary, collapsed, or on another tab.
- **A disabled button always says why** on the same line.
- **One number per concept, everywhere** (see [Numbers](#numbers-one-source-of-truth)).
- **One recommendation, everywhere.** The backend computes it once; every tab shows the same one.
- **"Optimized" means a session with the current settings met the target**, with graphics, watts and FPS limit all
  applied (graphics may be "not editable", and watts "set by hand" on devices SweetSpot can't set them on).
- **Nothing changes until the player presses an action that says so**: *Apply and play*, *Apply without playing*,
  *Apply now* (in game), *Re-apply*, *Use these watts*, or a fix. Each one lists what it will change, and a backup of the
  game's settings is kept. By pressing it the player also agrees to what the list says will happen later, and nothing
  else:
  - the profile's watts and FPS limit are set every time the game opens (again a few seconds later and after resume
    from sleep, because Steam may reset them), and undone when it closes;
  - graphics found after the first play are applied at the next launch, if the list said so.
- **The player's own changes win.** If the player changes the watts in Steam's power menu (or in Power Control) during
  play, SweetSpot keeps that value for the rest of the session and doesn't count the session as a check.
- **Temperature is shown, not acted on**, except the existing in-game warning when the processor stays very hot.
- **Same journey on every handheld.** Device differences change what a step can do, not the steps.

## States

One state per game, computed by the backend, never by stitching flags in the UI. With no game page focused and no
game running, the panel is in **game list mode** instead (see [Screen by screen](#screen-by-screen)).

| State | Meaning | Step header | Primary button |
|---|---|---|---|
| `new` | Nothing applied yet | ① Choose | **Apply and play** |
| `applied` | A profile is applied; no counting session with it yet | ② Play | **Play** |
| `playing` | The game is running | ② Play | see [In game](#playing-in-game) |
| `optimized` | Applied, and the last counting session with these settings met the target | ③ Done | none |
| `attention` | Something needs the player's decision (reasons below) | per reason | **the fix** |

When more than one applies, the first in this order wins: `playing` > `attention` > `optimized` > `applied` > `new`.
Steps: **① Choose → ② Play 5 min → ③ Done.** Choosing and applying happen together; the play that follows is the check.

### When the game closes

Exactly one outcome, the first that matches:

1. **Abnormal exit** (see Crash below): the session doesn't count. Second in a row → `attention` (crash); otherwise
   the previous state, with the card "The game closed unexpectedly".
2. **Nothing was applied** (game started outside the panel and "Apply now" not pressed): stays `new`. The session is
   kept in Measure as "no profile".
3. **"Apply now" was pressed during this session**: → `applied`, card "Applied Balanced; graphics next time you start
   the game. Play again to check." The session doesn't count.
4. **Watts couldn't be kept** during this session (the power backend refused them, or the limit was reset and setting
   it again didn't hold): → `attention` (watts not applied). The session doesn't count.
5. **Graphics were looked for the first time** (they were "unknown yet"): found → `applied`, card "Found this game's
   graphics settings; they'll be applied next time. Play again to check." Found but not editable → the game is marked
   "graphics not editable" and the session is judged as in 11, with the card starting "This game's graphics can't be
   changed by SweetSpot; its FPS limit and watts still apply."

6. **The game changed applied settings**: → `attention` (settings changed). The session doesn't count.
7. **"Use these watts" was pressed** during this session: → `applied`, card "Saved 7 W for Balanced. Play again to
   check." The session doesn't count.
8. **The player changed the watts during play**, or the lowest-watts test ran without its result being used: previous
   state; the session is kept in Measure but doesn't count.
9. **Shorter than 5 minutes**: previous state; card "Session too short to check (4 of 5 min)".
10. **First counting session after a game update** (Steam reports a new build): meets the target → `optimized`;
   misses → `applied`, card "The first session after an update often loads slowly (shaders); play once more to check."
11. **Counting session**: meets the target → `optimized`; misses → `attention` (target missed).

"Read back" below means reading the device's actual limit after setting it.

### Other transitions

| Event | From | To |
|---|---|---|
| Apply and play / Apply without playing | `new`, `applied`, `attention` | `applied` (the game launches for "and play") |
| Game opens (from the panel or anywhere else) | any | `playing` |
| Apply now (in game, nothing applied) | `playing` | stays `playing`; watts and FPS limit set now, graphics at next launch |
| Play anyway (from `attention`) | `attention` | the game launches; the next counting session is judged normally |
| Re-apply / Keep the game's settings | `attention` (settings changed) | `applied` ("keep" marks the profile custom), unless another reason remains |
| Try another Proton | `attention` (crash) | `applied`; two more abnormal exits → `attention` with the next version, or "all available versions tried" |
| How to fix (watts) | `attention` (watts not applied) | stays until a session where the watts held; then judged as a normal session |
| A target-missed option | `attention` (target missed) | `applied` |
| Use these watts (lowest-watts result, shown in game) | `playing` | the watts are set now; profile marked custom; on close → `applied` (that session doesn't count) |
| Change profile / Try better graphics | `applied`, `optimized`, `attention` | `applied` (from `attention`: see the rule under Attention reasons) |
| Restore backup (only with the game closed; disabled in game with "Close the game to restore") | `applied`, `optimized`, `attention` | `new` |

### Attention reasons

A game can have several reasons at once; the first in this table is shown, the rest are listed under it. Each one
clears on its own:

- **Crash**: after a session without an abnormal exit.
- **Settings changed**: on Re-apply or Keep the game's settings.
- **Watts not applied**: after any session of 5 minutes or more where the watts held (read back correctly), even if
  that session doesn't count as a check for other reasons.
- **Target missed**: when an option is applied, or when a later counting session meets the target.

A fix clears only its own reason. After any action from `attention`, the state is `applied` only if no reason is left;
otherwise it stays `attention` and shows the next reason. **Change profile** clears settings changed and target missed
(the new profile has neither); **Restore backup** clears all reasons except crash (→ `new`, or `attention` if a crash
reason remains).

| Reason | Detected by | Text | Header | Buttons |
|---|---|---|---|---|
| Crash | Two abnormal exits in a row: the game ended within 2 minutes of launch without the player quitting (crash signs in the Proton log, or a non-zero exit). Quitting from the game's menu never counts | "Closed unexpectedly twice within 2 minutes with Proton 9" | ② Play | **Try Proton 10** |
| Settings changed | On close, the config file no longer matches what was applied | "The game changed 4 settings since you applied Balanced" | ② Play | **Re-apply** · Keep the game's |
| Watts not applied | The backend refused the value, or after setting it the limit reads differently while Steam's and Power Control's own settings did not change (so it wasn't the player) | Ally: "Power Control did not accept 18 W"; Deck: "Something keeps resetting the limit to 15 W" | ② Play | **How to fix** (opens the relevant menu) |
| Target missed | The last counting session is below 90 % of the target | "Balanced reached 42 of 60 FPS" | ① Choose | A **choice**, one preselected (below) |

**Target missed: the choice.** Up to three options, each with its expected result from measured data (or
"estimated"):

- **Lower graphics**: the graphics of the next profile down, keeping the current limit and FPS target (shown as
  "Battery graphics · 9 W · 60 FPS", custom). Not offered for games whose graphics can't be edited, or already at the
  lowest graphics.
- **More watts**: the next profile's limit above the current one, or the device's maximum (shown as "12 W"). Not
  offered at the maximum.
- **Lower FPS**: the highest step of the FPS ladder at or below the measured average, e.g. 40 after measuring 42.
  Not offered below 30; then only the other options, or none.

Preselected: More watts if the measured draw was at the limit and there is headroom; otherwise Lower graphics;
otherwise Lower FPS. If the session after a fix misses again, Lower FPS is preselected. If no option is left, the
block says "This game can't reach 30 FPS on this device", and Play anyway becomes the primary button.

## Screen by screen

### Game list mode (no game)

The sentence "Open a game's page in your library, or start a game" plus **recent and installed games with their
state**: "New" (`new`), "To play" (`applied`), "Optimized" (`optimized`), "Needs attention" (`attention`), and
"Playing" for the running game. Selecting one opens its library page and the panel follows it.
The Measure and Game tabs say "Pick a game first" and show the same list.

### `new`: ① choose and apply

- The four profile cards, compact: name, FPS target, power limit, estimated battery hours (tag "estimated" until
  measured). The recommended one is preselected and marked "Recommended". For games whose graphics are not editable,
  the cards show only FPS target, watts and hours, and Quality is hidden and never recommended (without graphics it
  would only be a lower limit than Performance).
- **"Customize"** (collapsed): FPS target, and battery hours. Battery hours pick the watts: SweetSpot uses the highest
  limit whose estimated hours reach the request. If the FPS target then looks unreachable, both are shown with
  "may not reach 60 FPS at 7 W"; the check play decides.
- **Primary: "Apply and play"**. Confirmation: "Balanced on this game: graphics (8 settings), limit 9 W, 60 FPS. A
  backup of your current settings is kept. Only this game is affected." Then it applies and launches the game, with a
  toast: "Playing with Balanced. Open SweetSpot any time to see the check."
- Secondary: **"Apply without playing"**, same confirmation, leads to `applied`.
- Graphics not editable: "I can't change this game's graphics, but I can set its FPS limit and watts", and the button
  becomes "Apply 9 W and 60 FPS and play".
- Graphics unknown yet: the confirmation adds "This game's graphics settings will be found when you close it and
  applied next time you play".

### `applied`: ② play

- What is applied, one note per part: "Graphics ✓ · limit 9 W ✓ · 60 FPS ✓". Special cases: "Graphics: not
  editable" or "Graphics: next time you play".
- **Primary: "Play"**. Text: "Play 5 minutes or more; I'll check that Balanced holds 60 FPS."
- Secondary: change profile, restore the backup from <date>.

### `playing`: in game

The top line always shows the game's state before the game opened; then the live part. At most one primary button,
in this order:

1. **Watts not applied** (detected now or before): orange line and **How to fix**. This must be visible in game.
2. **Nothing applied** (game started outside the panel): the profile cards and **"Apply now"**. Confirmation:
   "Balanced: limit 9 W and 60 FPS now, for this game only. Graphics (8 settings) next time you start it, with a
   backup." The session counts only from the next launch.
3. Otherwise no primary button: "Checking Balanced · 2:30 / 5:00 · 58 FPS · uses 8 W · 65 °C" with a progress bar
   (for an optimized game: "Optimized · Balanced — checking again"). After 5 min: "Enough data. Keep playing, or close
   the game to see the result."

Secondary: **"Find the lowest watts (2 min)"**. A session that includes this test doesn't count as a check; the panel
says so before it starts. Its result is shown with **"Use these watts"**; nothing changes until it is pressed.

Every play is measured the same way, also once the game is optimized.

### `attention`: one decision

- Orange block with the first reason's text, and the other active reasons listed under it in one line each.
- **Primary: the reason's fix** (table above). For **target missed**, the options are cards like the profile cards,
  each with expected FPS and battery hours (tagged measured or estimated), one preselected; the primary button is
  **"Apply and play"** with the selected option (same confirmation as in `new`), and "Apply without playing" is
  secondary.
- **Crash with no Proton left**: "All installed Proton versions closed this game. Install the latest GE-Proton with
  Wine Cellar (in the Decky menu) and come back." No primary button.
- **How to fix**, per case:
  - Power Control refused: "Power Control did not accept 18 W. Check that its power control is on for this game",
    button opens Power Control.
  - Limit reset by something else: "Something keeps resetting the limit to 15 W. Another power plugin or tool may be
    doing it", button shows a short checklist (other power plugins, Steam's per-game power profile).
  - SweetSpot's helper failed (Ally): "SweetSpot couldn't set 18 W", button shows the error and suggests Power Control.
- Secondary: **Play anyway**, change profile, restore the backup from <date>, and "More" as in `optimized`.

### After closing the game: the result

A Steam notification with the result, and the same text as a card at the top of the panel until the next play:

- Met: "✓ Balanced holds 60 FPS with limit 9 W · about 4 h 10 min of battery (measured)" → `optimized`.
- Missed: "Balanced reached 42 of 60 FPS. Open SweetSpot to choose what to change" → `attention`.
- Too short, abnormal exit, first session after an update, graphics just found: the cards listed in
  [When the game closes](#when-the-game-closes).

### `optimized`: ③ done

- Green block: **"✓ Optimized · Balanced"**, "Graphics ✓ · limit 9 W ✓ · 60 FPS ✓", and the date of the session that
  proved it.
- **No primary button.** Under "More": change profile, try better graphics (a profile with better graphics; the next
  play checks it), "Play and find the lowest watts" (launches the game; the test
  is then the first item in the in-game panel), restore the backup from <date>, edit graphics settings by hand, set watts by
  hand (marks the profile "custom" and needs a new check). For games whose graphics can't be edited, the two graphics
  actions are hidden.

## Numbers: one source of truth

| Concept | Name in the UI | Comes from | Shown on |
|---|---|---|---|
| Power limit | "limit 9 W" | The profile, or "Use these watts" | Optimize, result card |
| Processor draw | "uses 8 W" | Session average | Measure, in game, result card |
| Device draw | never shown as watts | Battery discharge (screen, memory… included) | Only as battery hours |
| Battery hours | "≈ 4 h 10 min" + measured/estimated | Measured sessions, else an estimate | Profile cards, result card, Measure |

Today a tab shows the device's draw in watts next to the limit, which reads as a contradiction (20 W vs 26 W). It will
show hours only. Short peaks above the limit are normal; the UI shows the average draw, never "27.8 of 25 W".

**Recommendation**: one backend function returns the profile, its watts and FPS target, and the reason ("measured:
holds 60 FPS with the least watts" / "estimated: no data yet"). The profile cards, Measure and the target-missed choice
all use it.

## Power: applying watts on every device

Watts are applied through one backend interface, using the first that exists:

1. **Power Control**: a separate Decky plugin some ROG Ally owners use (called "Panel de Control" in Spanish), when
   it is installed **and its power control is on**. Only one program should write the limit, so SweetSpot doesn't
   write it: it sends the game's watts to Power Control, which saves them for that game and sets them. If Power Control
   refuses, that is "watts not applied". If Power Control is installed with its power control off, it doesn't write,
   and the next backend is used.
2. **SteamOS Manager**: the system service Steam itself uses to set the limit (no administrator rights needed).
   Present on the Steam Deck LCD (3–15 W) and the ROG Ally X (up to 30 W). Expected on the Deck OLED (untested).
3. **SweetSpot's own helper**: writes the ROG Ally's power limits directly, as a last resort. It exists only for the
   Ally; if decision 4's test fails on the Ally, the helper stays ahead of SteamOS Manager there.

With none of them (a Deck without SteamOS Manager, an unsupported device), SweetSpot doesn't set watts: the cards
show the watts to set by hand in the device's own power menu, and "watts not applied" is never raised. The applied
line says "limit 9 W (set it by hand)", and the game can reach `optimized`: the check measures FPS with whatever limit
is set.

Measured on the Steam Deck LCD on Dec 16, against Steam's own power menu ("TDP limit" toggle and slider):

| Event | What happened |
|---|---|
| SweetSpot sets 10 W, no game running | Applied at once and kept |
| Game opens | Steam left the limit alone |
| SweetSpot sets 11 W, then 7 W, during play | Applied and kept, also with Steam's TDP limit on |
| Game closes | Steam resets it: to the maximum with its TDP limit off, to its own slider value with it on |
| Player turns Steam's TDP limit on or off | Steam writes its own value |

So SweetSpot sets the watts when the game opens, again a few seconds later and after resume from sleep, and lets
Steam restore its own value when the game closes. Steam's slider doesn't show values set by others (it said 11 W
while the limit was 9 W), so when Steam's TDP limit is on, the panel says "Steam's power menu shows its own value;
this game uses 9 W", with a button to open that menu. If the player moves that slider during play, their value wins
for the session (see Principles). SweetSpot tells the player's change apart from a reset by watching Steam's (and
Power Control's) own settings: if they changed, it was the player; if the limit moved while they didn't, it was a
reset, and SweetSpot sets the game's watts again.

## FPS limit

SweetSpot sets the FPS limit in gamescope, SteamOS's game compositor, when the game opens, and removes it when the
game closes. Tested on the Ally X (Fields of Mistria, 120 → 45/40/30) and on the Deck LCD (Ep I Racer, 60).
On the Ally X, Steam doesn't manage the frame rate itself, so nothing competes. On the Deck, Steam's own "framerate
limit" can also set it; when it is on, the panel says "Steam's framerate limit is also on; this game uses 60 FPS",
with a button to open that menu.

## Must be tested before the power and FPS work ships

- SteamOS Manager on the ROG Ally X, and alongside Power Control (only one writes).
- Resume from sleep, on both devices.
- A game with a Steam per-game power profile, on both devices.
- Steam's framerate limit on the Deck together with SweetSpot's FPS limit.
- Whether Steam's power menu resets the limit on the Ally X as it does on the Deck.
- 40 FPS on the Deck LCD at 60 Hz versus at 40 Hz (smoothness), to decide whether SweetSpot should also set the refresh
  rate there.

## Tabs after the change

- **Optimize** (today "Profile"): the journey above. Nothing else on its first screen.
- **Measure**: session history, the lowest-watts test, battery hours per profile.
- **Game**: Proton and launch options, crash history, known issues as a checklist, the settings file under
  "Advanced".
- **Power** is removed as a tab: the limit is part of the profile; setting watts by hand moves under "More".

## Copy rules

- At most one primary button per screen; a disabled button says why.
- Status labels don't look like buttons.
- No raw values: "1" becomes "Medium"; no file paths outside "Advanced"; no word broken mid-line.
- One language per screen: setting names are translated, or kept in the game's own words, never mixed.
- No jargon on the first screen: "watts", "limit" and "graphics", not "TDP"; "FPS" stays.
- "Only affects this game" is said once, in the apply confirmation.

## Owner decisions (Dec 16)

0. One FPS ladder for every device, 30 · 40 · 45 · 60 · 90 · 120, without steps above the screen's refresh rate.
   Default targets per profile follow the rule in [Words](#words).

1. "Apply without playing" exists as a secondary action and leads to `applied`, never to `optimized`.
2. The panel launches the game ("Apply and play", "Play").
3. The Power tab is removed; setting watts by hand lives under "More" and marks the profile custom.
4. On the Ally, SteamOS Manager is preferred over SweetSpot's own helper, if the Ally test matches the Deck;
   otherwise the helper stays first there.
5. With Steam's TDP limit on, SweetSpot warns and links to that menu; the player's slider change wins for the session.
6. Target missed offers a choice (lower graphics / more watts / lower FPS), one preselected.
7. A different Proton is suggested only after two abnormal exits in a row, never after a normal quit.
8. In game with nothing applied, "Apply now" sets watts and FPS at once; graphics at the next launch.

## To settle while drawing the mockups

From blind review 4, not blocking: which game the panel follows when one game runs and another's page is focused;
whether the result card and the green block can show together; where the Steam warnings appear; whether "set watts by
hand" is reachable outside `optimized`; whether a crash after 2 minutes still counts as a session; whether "change
profile" reuses the `new` cards; whether Restore backup also clears watts saved in Power Control; what happens if an
update moves the config file; how Steam's per-game power profile shows up once tested; the step header for `playing`
with nothing applied.

## Plan (separate PRs, in this order)

1. **Power and FPS backends**: the tests above, the SteamOS Manager backend, setting on open / a few seconds later /
   after resume, the Steam warnings. Validated in gameplay on the Ally X and the Deck. Ships first, so no device shows
   "watts not applied" by default.
2. **States and one primary button**: the state and recommendation functions, the transitions above, the step header,
   all screens above including the game list, the result notification and the short-session notice, the target-missed
   choice. The Power tab stays as it is until PR 3.
3. **Numbers and tabs**: one number per concept, the Power tab folded into Optimize, Measure and "More".
4. **Copy pass**: wording, jargon, translated setting values.

Before any code, each PR's screens are drawn as mockups and checked by a reviewer with no context. The mockups follow
the number and copy rules from PR 2 on, so reviewers don't see old jargon; PRs 3 and 4 then bring the remaining tabs
and texts in line. After the code,
each PR is tested in real gameplay on both devices and checked again by a reviewer with no context.

## History

- **v1**: first draft.
- **v2**, after blind review 1: profile applied before the check play (v1 measured the old graphics); `applied` state;
  attention order and detection; separate "unknown yet" and "not editable" graphics; watts per device; power work
  first; glossary.
- **v3**, after blind review 2 and the owner's decisions: transitions table and full state order; the game already
  running; crash defined (two abnormal exits); target missed as a choice; "meets the target" defined; every automatic
  change named in the principles; FPS limit section; the Power Control case fixed; result notification; game list
  moved to PR 2; FPS drop after an update merged into "target missed", with the first session after an update not
  counting.
- **v4**, after blind review 3: default FPS targets per screen (to confirm); "Lower graphics" defined (keeps watts and
  FPS); one ordered list of outcomes when the game closes; transitions for every button and failure; the in-game
  screen for every state; game list as a panel mode; Power Control routing and telling the player's slider from a
  reset; fallbacks when no power backend exists; options hidden when they can't apply.
- **v5**, after blind review 4: the `attention` screen; attention reasons as a set with clearing rules; "Apply now"
  and "watts not kept" as close outcomes; "Use these watts" in game; the no-power-backend case; "How to fix" per
  case; the owner's FPS ladder and default targets per profile; non-blocking items listed for the mockups.
- **v5.1**, after blind review 5: "Use these watts" close outcome; one rule for clearing attention reasons; the card
  for graphics found not editable; graphics order of the profiles; game list labels.
