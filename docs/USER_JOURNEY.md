# SweetSpot user journey: "optimize this game"

Status: **draft v7 for review** (Dec 16, 2026). Nothing here is implemented yet.
v7 adds [Graphics: making sure the game uses them](#graphics-making-sure-the-game-uses-them) and makes it the first
PR (see [History](#history)). Mockups:
the design canvas "SweetSpot — recorrido «optimizar este juego»" (11 screens, Steam Deck LCD, in Spanish).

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
- **Chosen profile**: the one the player picked for this game. If the player changes its FPS target, battery hours,
  watts or graphics, it is shown as "Balanced · custom".
- **Power limit** ("límite de potencia"): always this name next to watts, never "limit" alone or "TDP". Explained once
  where profiles are chosen: "fewer watts, more battery and less heat".
- **FPS limit**: the frame-rate cap set while the game runs; it equals the profile's FPS target.
- **Session**: one play of the game, measured in the background (average FPS, watts, temperature, battery). Only
  sessions of 5 minutes or more count, counted in wall time from launch ("4 of 5 min" means 4 minutes since the game
  opened). The first minutes (menus, loading) are left out of the averages. Time asleep doesn't count.
- **Meets the target**: the session's average FPS is at least 90 % of the FPS target (54 for 60).
- **Graphics settings**: the game's own settings, which SweetSpot edits in its config file while the game is closed.
  For some games this is not possible: **unknown yet** (SweetSpot finds the file after the first play) or **not
  editable** (the game stores them in a format SweetSpot can't change).
- **"Save more battery" test** (internally the lowest-watts test): an optional 2-minute in-game test that lowers the
  watts step by step to find the lowest that still meets the target. Offered only once the game is `optimized`, never
  during the first check.
- **Proton**: the compatibility layer that runs Windows games on SteamOS; it has versions, and a game may work better
  with another one.
- **Power backend**: whatever SweetSpot uses to set the watts on this device (see [Power](#power-applying-watts-on-every-device)).

## Principles

- **Graphics first.** SweetSpot's main job is setting each game's graphics automatically. Every screen leads with
  the graphics: which settings change, from what to what, and whether the game kept them. The FPS limit and the power
  limit support that and come second, in smaller text.
- **One screen answers "what now?".** The first tab shows the game's state, a step header and **at most one primary
  button**. Everything else is secondary, collapsed, or on another tab.
- **A disabled button always says why** on the same line.
- **One number per concept, everywhere** (see [Numbers](#numbers-one-source-of-truth)).
- **One recommendation, everywhere.** The backend computes it once; every tab shows the same one.
- **"Optimized" means a session with the current settings met the target**, with graphics, watts and FPS limit all
  applied (graphics may be "not editable", and watts "set by hand" on devices SweetSpot can't set them on).
- **Nothing changes until the player presses an action that says so**: *Apply and play*, *Apply without playing*,
  *Prepare Balanced* (in game), *Set Balanced's again*, *Use these watts*, or a fix. Each one lists what it will change, and a backup of the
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
| `new` | Nothing applied yet | ① Choose | **Apply Balanced and play** (names the selected profile) |
| `applied` | A profile is applied; no counting session with it yet | ② Try | **Play** |
| `playing` | The game is running | ② Try (① Choose with nothing applied) | see [In game](#playing-in-game) |
| `optimized` | Applied, and the last counting session with these settings met the target | ③ Done | none |
| `attention` | Something needs the player's decision (reasons below) | per reason | **the fix** |

When more than one applies, the first in this order wins: `playing` > `attention` > `optimized` > `applied` > `new`.
Steps: **① Choose → ② Try 5 min → ③ Done** ("Elegir → Probar 5 min → Listo"); in `attention` step ② reads
**② Retry**, in orange, so the player doesn't feel sent back to the start. Choosing and applying happen together; the play that follows is the check.

### When the game closes

Exactly one outcome, the first that matches:

1. **Abnormal exit** (see Crash below): the session doesn't count. Second in a row → `attention` (crash); otherwise
   the previous state, with the card "The game closed unexpectedly".
2. **Nothing was applied** (game started outside the panel and "Prepare Balanced" not pressed): stays `new`. The session is
   kept in Measure as "no profile".
3. **"Prepare Balanced" was pressed during this session**: → `applied`, card "Applied Balanced; graphics next time you start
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
8. **The player changed the watts during play**, or the "Save more battery" test ran without its result being used: previous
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
| Prepare Balanced (in game, nothing applied) | `playing` | stays `playing`; watts and FPS limit set now, graphics at next launch |
| Keep Balanced (from `attention`; was "Play anyway") | `attention` | the game launches unchanged; the next counting session is judged normally |
| Set Balanced's again / Keep mine | `attention` (settings changed) | `applied` ("keep mine" saves the changed values as a custom profile), unless another reason remains |
| Try another Proton | `attention` (crash) | `applied`; two more abnormal exits → `attention` with the next version, or "all available versions tried" |
| Open the menu / Fixed it: set 9 W again (watts) | `attention` (watts not applied) | "fixed it" sets the watts again now; the reason stays until a session where the watts held |
| A target-missed option | `attention` (target missed) | `applied` |
| Use these watts ("Save more battery" result, shown in game) | `playing` | the watts are set now; profile marked custom; on close → `applied` (that session doesn't count) |
| Change profile / Try better graphics | `applied`, `optimized`, `attention` | `applied` (from `attention`: see the rule under Attention reasons) |
| Restore my settings from <date> (only with the game closed; disabled in game with "Close the game to restore"; asks for confirmation) | `applied`, `optimized`, `attention` | `new` |

### Attention reasons

A game can have several reasons at once; the first in this table is shown, the rest are listed under it. Each one
clears on its own:

- **Crash**: after a session without an abnormal exit.
- **Settings changed**: on "Set Balanced's again" or "Keep mine".
- **Watts not applied**: after any session of 5 minutes or more where the watts held (read back correctly), even if
  that session doesn't count as a check for other reasons.
- **Target missed**: when an option is applied, or when a later counting session meets the target.

A fix clears only its own reason. After any action from `attention`, the state is `applied` only if no reason is left;
otherwise it stays `attention` and shows the next reason. **Change profile** clears settings changed and target missed
(the new profile has neither); **Restore backup** clears all reasons except crash (→ `new`, or `attention` if a crash
reason remains).

| Reason | Detected by | Text | Header | Buttons |
|---|---|---|---|---|
| Crash | Two abnormal exits in a row: the game ended within 2 minutes of launch without the player quitting (crash signs in the Proton log, or a non-zero exit). Quitting from the game's menu never counts | "Closed unexpectedly twice within 2 minutes with Proton 9" | ② Retry | **Try Proton 10** |
| Settings changed | On close, the config file no longer matches what was applied | "2 graphics settings are no longer Balanced's", the likely cause (changed in the game's menu, or reset by an update), then a table: setting, Balanced's value → current value, and "the other 6 unchanged ✓" | ② Retry | **Set Balanced's again** · Keep mine (custom profile). Nothing is touched until the player picks |
| Watts not applied | The backend refused the value, or after setting it the limit reads differently while Steam's and Power Control's own settings did not change (so it wasn't the player) | Ally: "Power Control did not accept 18 W"; Deck: "Something keeps setting the power limit back to 15 W". A line confirms the graphics are fine | ② Retry | **Open the menu that does it** (Steam's performance menu, or Power Control) · "Fixed it: set 9 W again". The checklist is on the screen, not behind a button |
| Target missed | The last counting session is below 90 % of the target | "Average 31 FPS (target 40)", then "with Balanced graphics and 9 W, in today's session (12 min); it used the whole power limit" | ② Retry | A **choice**, one preselected (below) |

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
block says "This game can't reach 30 FPS on this device", and Keep Balanced becomes the primary button.

## Screen by screen

### Game list mode (no game)

The heading "Choose a game", then "Choosing one opens its library page and this menu follows it. Opening the page or
starting the game works too", and **recent and installed games with their state**: "New" (`new`), "Waiting to be
tried" (`applied`; "Pendiente de probar"), "Optimized" (`optimized`), "Needs attention" (`attention`), and "Playing"
for the running game. The Measure and Compatibility tabs say "Pick a game first" and show the same list.

### `new`: ① choose and apply

- Heading "Choose a profile: how do you want it to look?". The four profile cards lead with the graphics: "Balanced · medium
  graphics", then a smaller line with FPS target, power limit and battery hours ("≈ 3 h", estimated until measured).
  Performance reads "medium graphics, more FPS". The **selected** profile has a filled radio with ✓ and a tinted
  background; the gamepad focus ring is separate, so focus never looks like selection. The recommended one is
  preselected and tagged "Recommended", with one line saying why ("the best balance between image and battery on
  Steam Deck", or the measured reason). For games whose graphics are not editable,
  the cards show only FPS target, watts and hours, and Quality is hidden and never recommended (without graphics it
  would only be a lower limit than Performance).
- **What changes in the game** with the selected profile: the first two settings as "current → new" (e.g. "Quality
  High → **Medium**", "Supersampling 2x → **Off**") and "See the 8 settings (6 change)", so the primary button stays
  near the top. Under the button, the reason it is recommended and the one-line power limit explanation; then a
  collapsed "More options: customize, apply without playing".
- **"Customize FPS, hours or power"** (collapsed; the only place to set watts by hand): FPS target, and battery hours. Battery hours pick the watts: SweetSpot uses the highest
  limit whose estimated hours reach the request. If the FPS target then looks unreachable, both are shown with
  "may not reach 60 FPS at 7 W"; the check play decides.
- **Primary: "Apply Balanced and play"**. Confirmation: title "Balanced on Metro 2033 Redux"; **all graphics
  settings** as "current → new" (unchanged ones marked "no change"); then "While you play: 40 FPS and a power limit of
  9 W, set every time you open the game and removed when you close it"; then the backup, "only this game", and the
  5-minute check. Buttons: "Yes, apply and open the game" (focused) · "Cancel (B)". Then it applies and launches the game, with a toast: "Playing with Balanced. Open SweetSpot any time to see the check."
- Secondary: **"Apply without playing"**, same confirmation, leads to `applied`.
- Graphics not editable: "I can't change this game's graphics, but I can set its FPS limit and watts", and the button
  becomes "Apply 9 W and 60 FPS and play".
- Graphics unknown yet: the confirmation adds "This game's graphics settings will be found when you close it and
  applied next time you play".

### `applied`: ② play

- Header "Balanced graphics applied", a one-line summary of them ("medium quality, no supersampling…"), "8 graphics
  settings set (6 changed, 2 already right) ✓", and a smaller line "When you play: 40 FPS and a power limit of 9 W ✓". Special cases:
  "Graphics: not editable" or "Graphics: next time you play".
- **Primary: "Play"**. Text: "Play 5 minutes or more. I'll check that the game keeps these graphics and reaches 40
  FPS."
- Under "More": change profile, and "Restore my settings from <date>" (destructive style, asks for confirmation).

### `playing`: in game

The top line always shows the game's state before the game opened; then the live part. At most one primary button,
in this order:

1. **Watts not applied** (detected now or before): the `attention` screen for that reason (below). This must be
   visible in game.
2. **Nothing applied** (game started outside the panel), step header ① Choose: "This game is open without a
   profile. Its graphics can only change with the game closed; pick one and I'll get it ready", the same profile
   cards as in `new` (graphics first, with hours), and **"Prepare Balanced"** (was "Apply now"). Under it: "Now: 40
   FPS and a power limit of 9 W. When you open the game again: its 8 Balanced graphics settings, with a backup of
   yours. The check is in that session." The session counts only from the next launch.
3. Otherwise no primary button: "Checking Balanced · 2:30 of 5:00" with a progress bar, a line "Balanced graphics (8
   settings) ✓ applied", and three live values with a verdict: FPS coloured against the target ("39 · target 40, fine from 36 ✓",
   green when it meets the target, orange when not), power as "8 W · uses · limit 9 W" (orange when above), and temperature with a
   word ("normal", "hot"). Under it: "Keep playing normally…", and "If you close before 5 minutes, this session
   doesn't count. Paused time counts; sleep doesn't." For an optimized game: "Optimized · Balanced — checking again".
   After 5 min: "Enough data. Keep playing, or close the game to see the result."

The "Save more battery" test is not offered here during a check; it starts from "More options" once the game is
`optimized`, and is then the first item of the in-game panel. A session that includes it doesn't count as a check.
Its result is shown with **"Use these watts"**; nothing changes until it is pressed.

Every play is measured the same way, also once the game is optimized.

### `attention`: one decision

- Orange block with the first reason's text, and the other active reasons listed under it in one line each.
- **Primary: the reason's fix** (table above). For **target missed**, under "What do I change?", the options are
  cards with the same radio selection as the profile cards ("More power: 12 W", "Lower graphics", "Lower FPS: 30"),
  each with what it keeps, its expected result ("should reach it (estimated)", or "already measured: 31 FPS") and
  battery hours, one preselected; the primary button names it, e.g. **"Apply more power and play"** (same
  confirmation as in `new`). Secondary: **Keep Balanced**. "Apply without playing", change profile and restore are
  under "More options".
- **Crash with no Proton left**: "All installed Proton versions closed this game. Install the latest GE-Proton with
  Wine Cellar (in the Decky menu) and come back." No primary button.
- **Watts not applied**, per case. The checklist is on the screen; the primary button opens the right menu; the
  secondary is "Fixed it: set 9 W again"; the live values show "13 / 9 W" in orange; footer "If it happens again,
  the check is in your next session":
  - Power Control refused: "Power Control did not accept 18 W. Check that its power control is on for this game",
    primary "Open Power Control".
  - Limit reset by something else: "Something keeps setting the power limit back to 15 W", checklist "1. The power
    limit in Steam's performance menu, or its profile for this game. 2. Another power plugin or tool", primary "Open
    Steam's performance menu".
  - SweetSpot's helper failed (Ally): "SweetSpot couldn't set 18 W", the error, and primary "Open Power Control" if
    installed.
- Otherwise the secondary actions are **Keep Balanced** and "More options" (change profile, restore, as in
  `optimized`).

### After closing the game: the result

A Steam notification with the result, and the same text as a card at the top of the panel until the next play:

- Met → `optimized`. Notification: "✓ Optimized: the game keeps Balanced's graphics and reaches 40 FPS". Card: "In
  today's session (17 min) the game kept its 8 graphics settings and averaged 40 FPS, using 8 W at 65 °C", then
  "Graphics · 8 of 8 settings kept ✓", "40 FPS average (target 40) ✓", "Power limit 9 W ✓", "Battery: about 3 h
  (from your session)", and "Nothing else to do. I'll keep checking every session and tell you if the game changes its
  graphics or drops below 40 FPS".
- Missed: "Balanced averaged 31 of 40 FPS. Open SweetSpot to choose what to change" → `attention`.
- Graphics changed: "2 graphics settings are no longer Balanced's. Open SweetSpot to choose" → `attention`.
- Too short, abnormal exit, first session after an update, graphics just found: the cards listed in
  [When the game closes](#when-the-game-closes).

### `optimized`: ③ done

- Green block: **"✓ Optimized · Balanced"**, the last session ("Last session: Dec 19, 42 min. About 3 h of battery
  (measured)"), and "Graphics · 8 of 8 settings kept ✓ · 40 FPS average ✓ · Power limit 9 W ✓".
- **No primary button.** "More options", in three groups:
  - **Improve**: "Try better graphics" (the next profile up; the next play checks it), "Save more battery (2-minute
    test)" (launches the game; finds the lowest power limit that keeps 40 FPS).
  - **Change**: "Edit graphics settings one by one", "Change profile", "Customize FPS, hours or power" (marks the
    profile "custom" and needs a new check).
  - **Undo**: "Restore my settings from <date>" (destructive style; asks for confirmation; also removes the FPS and
    power limits).

  For games whose graphics can't be edited, the two graphics actions are hidden.

## Graphics: making sure the game uses them

Graphics are SweetSpot's core, so the panel must not say "8 of 8 settings kept" unless it knows. Today it can't.

**What happened (Spider-Man Remastered, Dec 15).** Balanced was applied to 18 settings in the game's Wine registry 9
seconds before the game finished closing. Today's check runs once, on the next close only, and then forgets what was
applied; here it ran right after the write and reported 18 of 18 kept before the game had used them. The player then
played 42 minutes; 4 minutes in, the game's graphics section was rewritten (the player changed the graphics in the game's
menu). A day later 5 of the 18 differ (texture quality 1 → 2, texture filtering 1 → 3, level of detail,
crowds and vehicles 1 → 0) and nothing noticed. The other four games with a profile still match, which only proves
their files didn't change, not that the game uses them.

**What happened (Galactic Racer).** The file still holds every value written, yet the owner saw differences. The
profile shown and the file disagree: the shown list includes settings SweetSpot never writes ("AMD FSR, Performance",
"Frame generation off", "Display mode"; Battery even shows "Motion blur: on"), one setting appears several times
because the game stores it in two places (Textures, Internal resolution), and a second resolution key the game also
has (`sg.ResolutionQuality=100` next to the written 67 %) and hardware ray tracing (on) are not handled at all.

**Ways it can go wrong**, most serious first:

1. **Wrong file.** The file is found by hints (known names, PCGamingWiki, which files change while playing). It can be
   a copy the game ignores, or one the game rewrites at start.
2. **Wrong scale.** Today a lower number is assumed to mean lower quality. In one game "1" is Low, in another High;
   some settings run 0–4, others are on/off. A wrong guess makes the panel say "Medium" while the game's menu says
   something else.
3. **The game changes them**: an overall quality preset that overrides the single settings, hardware auto-detection
   (possibly only in memory, leaving the file intact), an update that resets or moves the file, Steam Cloud restoring
   an older copy after the game closes.
4. **Written at the wrong moment, checked at the wrong moment**: while the game is still closing, and checked once,
   before playing.

**Rules.**

- **When to write.** Only with the game fully closed: no process of the game or of its Wine prefix (including
  `wineserver`) for 5 seconds, checked again right before writing; never during the exit (the button shows "Waiting
  for the game to close…"). With "Apply and play" the write happens before the panel launches the game. Graphics
  "applied at the next launch" (Prepare Balanced, graphics found after the first play) are written as soon as the game
  has fully closed, after Steam Cloud has finished syncing, not at launch.
- **What SweetSpot stores.** The values it wrote are stored per game until the player restores, changes profile or
  picks "Keep mine".
- **When to check.** At every close (after Steam Cloud has finished syncing) and again right before each launch from
  the panel. The check compares meaning, not text ("1.0" = "1", key order and formatting ignored), and only the
  settings SweetSpot wrote, across every file it wrote (an ini and the registry can both be used).
- **Who changed it.** SweetSpot can't see the game's menu, so it uses timing:
  - settings that changed within about 30 seconds of launch, or several at the same moment with no menu visit
    possible (before the first frame), are **set by the game**;
  - otherwise they are **changed in the menu** (likely by the player).
  The Settings changed screen states the likely cause. Settings set by the game are not written again for that game;
  the list shows them as "the game sets it itself" and they don't count against "kept": the result reads "7 of 8
  kept, 1 set by the game".
- **Confirmed file.** A file is **confirmed** once the game is seen writing it (its modification time, or the registry
  section's timestamp, changes while the game runs), or once it comes from a checked file (below). An unconfirmed file
  is never dropped or replaced automatically: the graphics line says "file not confirmed yet" and Compatibility offers
  "Look for the settings file again". A game whose file is not confirmed can still become `optimized`, because the
  target is measured in play; the graphics line keeps saying "not confirmed".
- **What "kept" means.** "✓ kept" is only shown for checked or learned games. For estimated games the line reads
  "file unchanged", because a game can override values in memory without touching the file.
- **A confidence for each game**, shown in small text under the graphics list and in Compatibility:
  - **Checked on a handheld**: settings, file and scale come from a file in SweetSpot's repository, written by playing
    the game and comparing with its menu. The most played games are added this way first.
  - **Learned from your game**: the scale comes from learning (below).
  - **Estimated**: everything else. Only true on/off toggles are changed (effects such as motion blur, chromatic
    aberration, VSync); settings with a number scale are left alone and listed as "not changed: scale unknown".
- **Learning the scale.**
  - *Passive*: whenever the file changes while the game runs, SweetSpot keeps the values. Two different states of the
    same setting already give its range; the overall preset key, if any, is the one that changes along with many
    others.
  - *Quick learn (optional, under "More options" on estimated games)*: "In the game's graphics menu, pick the lowest
    preset, then close the game"; then the same with the highest preset. Comparing the two gives each setting's range
    and direction, and finds the overall preset key. These two launches are a separate step: they don't count as
    sessions and don't raise Settings changed.
- **Overall preset keys** (one "quality: custom / low / high" value) are set to "custom" when one exists and the game
  needs it for single settings to stick; known from the checked file or from learning.
- **The list is what is written.** Every line in a profile's graphics list comes from a setting SweetSpot writes and
  checks; text-only lines (from research summaries) are dropped. A menu setting stored in several keys is one line,
  and all its keys are written together. Keys that duplicate a written setting (a second resolution or quality key)
  and heavy settings on a handheld (hardware ray tracing) are written too, or the line says what is left as is.
- **Names from the game's menu.** Each setting has its own name (no two settings both called "Textures"), and values
  use the menu's words when the scale is known ("High", "16x"); otherwise the raw number is not shown, only "changed".

**Before it ships**, in real gameplay on the Ally X and the Deck: Spider-Man Remastered, Forza Horizon, Galactic
Racer and the games where the owner saw differences. For each, apply a profile, play, close, then open the game's
menu and compare it setting by setting with SweetSpot's list, screenshot included.

## Numbers: one source of truth

| Concept | Name in the UI | Comes from | Shown on |
|---|---|---|---|
| Power limit | "power limit 9 W" | The profile, or "Use these watts" | Optimize, result card |
| Processor draw | "8 / 9 W" in game, "using 8 W" in text | Session average | Measure, in game, result card |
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
- **Measure**: session history, the "Save more battery" test, battery hours per profile.
- **Compatibility** (today "Game"): ProtonDB rating (moved off the game header), Proton and launch options, crash
  history, known issues as a checklist, the settings file under "Advanced".
- **Power** is removed as a tab: the limit is part of the profile; setting watts by hand moves under "More".

## Copy rules

- At most one primary button per screen; a disabled button says why.
- Status labels don't look like buttons.
- No raw values: "1" becomes "Medium"; no file paths outside "Advanced"; no word broken mid-line.
- One language per screen: setting names are translated, or kept in the game's own words, never mixed.
- No jargon on the first screen: "power limit", "watts" and "graphics", not "TDP"; "FPS" stays.
- Graphics before numbers: a line about graphics comes before FPS and watts, in larger text.
- Every primary button names what it applies ("Apply Balanced and play", "Apply more power and play").
- Selection and gamepad focus never look alike: selection is a filled radio with ✓, focus is a ring.
- Destructive actions (restore) have their own style and ask for confirmation.
- "Only affects this game" is said once, in the apply confirmation.

## Owner decisions (Dec 16)

0. One FPS ladder for every device, 30 · 40 · 45 · 60 · 90 · 120, without steps above the screen's refresh rate.
   Default targets per profile follow the rule in [Words](#words).

1. "Apply without playing" exists as a secondary action and leads to `applied`, never to `optimized`.
2. The panel launches the game ("Apply and play", "Play").
3. The Power tab is removed; setting watts by hand lives in "Customize FPS, hours or power" and marks the profile
   custom.
4. On the Ally, SteamOS Manager is preferred over SweetSpot's own helper, if the Ally test matches the Deck;
   otherwise the helper stays first there.
5. With Steam's TDP limit on, SweetSpot warns and links to that menu; the player's slider change wins for the session.
6. Target missed offers a choice (lower graphics / more watts / lower FPS), one preselected.
7. A different Proton is suggested only after two abnormal exits in a row, never after a normal quit.
8. In game with nothing applied, "Prepare Balanced" (was "Apply now") sets watts and FPS at once; graphics at the
   next launch.
9. Graphics come first: automatic graphics configuration is SweetSpot's core; the FPS and power limits are needed
   but secondary.
10. Making sure the game uses the graphics SweetSpot sets is the first PR (backend), before the power and FPS work;
    its screens come with PR 3.

## To settle while drawing the mockups

Settled by the mockups: setting watts by hand is "Customize FPS, hours or power", reachable wherever profiles are
chosen; "change profile" reuses the `new` cards; the step header for `playing` with nothing applied is ① Choose; the
result card replaces the green block until the next play.

Still open, not blocking: which game the panel follows when one game runs and another's page is focused; where the
Steam warnings appear; whether a crash after 2 minutes still counts as a session; whether Restore also clears watts
saved in Power Control; what happens if an update moves the config file; how Steam's per-game power profile shows up
once tested.

## Plan (separate PRs, in this order)

1. **Graphics the game really uses, backend** (today's screens): writing only with the game fully closed and after
   Steam Cloud, the stored applied values, the check at every close and before launch by meaning, who changed it by
   timing, confirmed files, passive learning, the first checked files for the owner's games,
   the list showing only what is written, and logs. Validated in
   gameplay against the game's own menu on the Ally X and the Deck. Today's screens only get the honest wording
   ("file unchanged" vs "kept", "set by the game").
2. **Power and FPS backends**: the tests above, the SteamOS Manager backend, setting on open / a few seconds later /
   after resume, the Steam warnings. Validated in gameplay on the Ally X and the Deck. Ships before the new screens,
   so no device shows "watts not applied" by default.
3. **States and one primary button**: the state and recommendation functions, the transitions above, the step header,
   all screens above including the game list, the result notification and the short-session notice, the target-missed
   choice, and the graphics screens: the confidence line, "set by the game" in Settings changed, quick learn and
   "Look for the settings file again". The Power tab stays as it is until PR 4.
4. **Numbers and tabs**: one number per concept, the Power tab folded into Optimize, Measure and "More".
5. **Copy pass**: wording, jargon, translated setting values.

Before any code, each PR's screens are drawn as mockups and checked by a reviewer with no context. The mockups follow
the number and copy rules from PR 1 on, so reviewers don't see old jargon; PRs 4 and 5 then bring the remaining tabs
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
- **v6**, after the mockups' first blind review and the owner's direction that graphics come first: graphics-first
  principle and copy rules; profile cards and the confirmation list the graphics settings; selection separate from
  gamepad focus; primary buttons name what they apply; steps "Choose → Try 5 min → Done" with "② Retry" in
  `attention`; the lowest-watts test renamed "Save more battery" and offered only once `optimized`; target missed with
  three options plus "Keep Balanced" (the rest under "More options"); watts not applied opens the right menu directly
  and can be retried; a settings-changed screen with the changed values; live values with verdicts; "power limit"
  everywhere; restore styled as destructive with confirmation; "More options" grouped; the Game tab becomes
  Compatibility; "Apply now" becomes "Prepare Balanced". Then, after the mockups' second blind review: exact counts
  ("6 changed, 2 already right"), the FPS tolerance shown, battery hours "from your session" instead of "measured",
  "profile" introduced on the first screen, the primary button higher on the first screen, a distinct confirm button,
  and what "Keep Balanced" does.
- **v7**, after the owner found graphics that no longer matched (Spider-Man Remastered): a section on making sure the
  game uses the graphics SweetSpot sets, and it becomes the first PR. Then, after blind review 6: PR 1 is backend
  only and the graphics screens join PR 3; when to write and check (after Steam Cloud, before launch, by meaning);
  who changed it by timing instead of asking twice; no automatic file downgrade; "kept" only for checked or learned
  games; estimated games change only on/off toggles; quick learn with the game's presets plus passive learning. And,
  from Galactic Racer: the graphics list shows only what is written, each setting once.
