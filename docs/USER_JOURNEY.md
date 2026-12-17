# SweetSpot design: "optimize this game"

Status: **draft v8, reviewed** (Dec 16, 2026). Replaces v1–v7 (see [History](#history)). Partly implemented: the
graphics check in PR #13.

## Why

SweetSpot's core job is setting each game's graphics automatically, setting by setting, to get the most out of a
handheld: the fine-tuning a player can't do with the game's own Low / Medium / High presets. The power limit and the
FPS limit support that.

v1–v7 grew a flow of states, steps, attention screens and automatic adjustments. The owner chose a much simpler model,
the one GeForce Experience uses:

- **SweetSpot shows, the player applies.** One table: the player's settings next to the optimal ones. One state:
  optimized or not. One button: Optimize. SweetSpot never changes anything on its own.
- **The player decides one thing: the goal** (Battery, Balanced or Quality). SweetSpot decides the graphics, the watts
  and the FPS limit that reach it.
- **It works for any game**, learning on the player's device. Checking games one by one doesn't scale: the community
  won't have the games we have.

## Principles

- **Graphics first.** Graphics rows come first in the table and in every message; watts and FPS follow.
- **Nothing changes until the player presses Optimize** (or Restore). Learning, measuring and recomputing the optimal
  settings happen in the background, but only ever change the "Optimal" column.
- **Optimal means optimal.** The "Optimal" column is the best setting for the chosen goal on this device, with no
  exceptions for taste. A setting of the player's that differs is marked as not optimal; the player decides whether to
  press Optimize.
- **Honest.** SweetSpot only says "optimized" for what it can check, says "file unchanged" rather than "kept" when it
  can't know the game uses the value, and lists the settings it doesn't know how to optimize yet.
- **Same journey on every handheld.** Device differences change the values, not the steps.

## Words

- **Goal**: *Battery* (longest play at a smooth rate), *Balanced* (good image at a higher rate) or *Quality* (best
  image the device can hold smoothly). Each goal has an **FPS target** from one ladder for every device, **30 · 40 ·
  45 · 60 · 90 · 120**, without the steps above the screen's refresh rate:

  | Screen | Battery | Balanced | Quality |
  |---|---|---|---|
  | 60 Hz (Deck LCD) | 30 | 40 | 40 |
  | 90 Hz (Deck OLED) | 40 | 60 | 60 |
  | 120 Hz or more (Ally X) | 40 | 60 | 60 |

  Balanced and Quality share the target and differ in graphics and watts: Quality spends more watts on a better image
  at the same smoothness. The higher steps (90, 120) are for the player to choose in "More options" (FPS target);
  above 60 a handheld rarely keeps both the image and the battery. On 60 Hz screens without variable refresh rate, 40
  and 45 may stutter: to be tested on the Deck.
- **Optimal settings**: SweetSpot's recommendation for this game, this device and this goal: each graphics setting,
  the power limit and the FPS limit.
- **Optimized**: every row SweetSpot knows how to optimize matches the optimal settings. Otherwise **not optimized**.
  The state always says how much it covers: "Optimized · 9 of 13 graphics settings" when some settings are still
  unknown, plain "Optimized" when all are known.
- **Power limit** ("límite de potencia"): always this name next to watts, never "TDP".
- **Session**: one play of the game, measured in the background (FPS, watts, temperature, battery). Only sessions of 5
  minutes or more count; the first minutes (menus, loading) are left out.
- **Meets the target**: the session's average FPS is at least 90 % of the FPS target.
- **Backup**: SweetSpot copies the game's settings right before every Optimize and every restore. "Restore my
  settings" goes back to the copy taken before the most recent Optimize; every copy is listed under "Advanced"
  (Compatibility tab): the original settings (the oldest copy, never removed) and the 5 most recent. Restoring any
  copy saves the current settings first, changes only the graphics, removes the FPS limit, keeps the goal and leaves
  the game "Not optimized".

## The journey

1. **First launch of a game.** A notice in the corner, a few seconds after the game opens, only the first time:
   "Learning Spider-Man. Play as usual; when you close it I'll show you how to optimize it." The
   player plays normally. SweetSpot finds the game's settings file and learns from any setting the player changes.
2. **When the game closes for the first time**, a notification: "Spider-Man: see how to optimize it" → opens the
   panel on that game. After that, a notification only when there is something new to apply (see step 6), at most
   once per new recommendation; never after every close.
3. **The panel** (SweetSpot's tab in the quick access menu, or the label on the game's library page):

   ```
   Spider-Man                                   Not optimized
   Goal:  (•) Battery · 40 FPS   ( ) Balanced · 60   ( ) Quality · 60
                                                 Yours       Optimal
   Texture quality                               High        High       ✓
   Shadow quality                                Very high   Very low   ●
   Ambient occlusion                             HBAO+       SSAO       ●
   Crowd density                                 Medium      Very low   ●
   Motion blur                                   On          Off        ●
   …8 more, 6 already optimal
   Power limit                                   15 W        9 W        ●
   FPS limit                                     none        40         ●
   [ Optimize ]
   ```

   - **The goal**: the first time, preselected from the situation (on battery: Battery; plugged in: Quality). After
     that, the game's own goal is remembered and wins; plugging in or unplugging never changes it, nor the state.
     Changing it recomputes the "Optimal" column at once.
   - **Battery hours** are shown only once a session has been measured ("about 3 h, measured").
   - **If the first session taught too little** (an unknown game where the player changed nothing), the graphics rows
     say what's needed to learn them (see [Learning](#1-learn-each-settings-values-and-order)); Optimize still applies
     the power and FPS rows.
4. **Optimize.** With the game closed, everything is applied at once, after a backup of the game's settings.
   With the game running, the power limit and FPS limit apply now; the graphics rows show "at the next launch" and
   are written as soon as the game has fully closed, because games read their settings only at startup.
5. **Play.** SweetSpot measures each session in the background. Notice at launch: "Spider-Man · Battery ✓ 40 FPS,
   9 W".
6. **After a few sessions, the recommendation may improve** (see [Learning from sessions](#4-learning-from-sessions)).
   The panel shows "Recommendation improved: Crowd density Very low → Low (you had room to spare)", the game turns
   "not optimized", and one notification says so. Nothing is applied until the player presses Optimize. Changes are
   rare by design: they need two sessions that agree.
7. **Afterwards**, the table simply reflects reality: if the player changes a setting in the game's menu, or a game
   update resets the file, that row turns ● and the game "not optimized". No extra questions or screens.

**Restore my settings**: always visible at the bottom of the panel, destructive style; goes back to the settings before
the most recent Optimize, with confirmation. Next to Optimize, one line says what happens: "If the game is open, power
and FPS change now and graphics when it closes. I keep a copy of your settings first."

## What the player sees where

| Place | Shows |
|---|---|
| Notice at launch | First time: "Learning Spider-Man…". Later: goal and status ("Battery ✓" or "not optimized") |
| Library page of the game | A small SweetSpot label in a neutral colour (it informs, it doesn't nag): "Not optimized", "Optimized · Battery ✓", "Improvement available", "Learning…"; opens the panel |
| Panel, game closed or running | The table, the goal, the state, Optimize |
| Panel, no game | The list of games with their state. A game the panel hasn't looked at yet is "Not checked" (only its graphics are known; power and FPS aren't), never "Optimized" |

## States

| State | When | Panel |
|---|---|---|
| **Learning** | The settings file hasn't been found yet (before the first close) | "Play once and close the game: I'll find its settings." The power and FPS rows already show, and Optimize applies them |
| **Not optimized** | At least one row differs | Only the rows to change (your value marked ●), the rest collapsed under "✓ n already optimal"; Optimize |
| **Improvement available** | The game was optimized and learning from sessions changed the recommendation | The new value explained ("there were spare FPS"), "Apply improvement" |
| **Optimized** | Every row matches | The rows collapsed under "✓ 11 already optimal", the last measured session, no primary button |
| **Graphics not editable** | The game keeps its settings where SweetSpot can't write them | Only the power and FPS rows, plus "This game's graphics can't be changed from here" |

The panel saves the state it computed, so the library label, the game list and the launch notice say the same as the
panel. The panel's tabs are Optimize, Measure (with the manual power controls that were their own tab) and
Compatibility.

Rows SweetSpot doesn't know how to optimize yet are listed collapsed under "I don't know how to optimize these yet (3)";
they don't count for the state, but the state line says how many there are (see **Optimized** in [Words](#words)).
The game's own preset setting ("Quality preset: Custom") is never a row (see below).

## How the "Optimal" column is built

### 1. Learn each setting's values and order

A settings file only says `TextureQuality=2`. What 2 means, which values exist and which way is "more quality" live in
the game, not the file, and differ even between settings of the same game (Spider-Man: textures 0 = Low, shadows 0 =
Very low, ambient occlusion 0 = Off, 1 = SSAO, 2 = HBAO+). SweetSpot never guesses a number's meaning.

Each setting is one of three kinds, and SweetSpot recommends a value only when it knows enough for that kind:

| Kind | Example | Needs to be known before recommending |
|---|---|---|
| **Toggle** | Motion blur On/Off | Which value is "on" (from words, engine or a checked profile) |
| **Scale** | Shadows Very low … Very high | The order and both ends |
| **Choice** | Ambient occlusion Off / SSAO / HBAO+ | Each value's meaning: only from a checked profile or the game's words |

Until then the setting is listed under "I don't know how to optimize these yet", with its raw value. Sources, in this
order:

1. **Engine knowledge**: Unreal's `sg.*` settings (0 Low … 4 Cinematic), settings stored as words (Low, Medium,
   High…; Performance, Quality…), and on/off toggles.
2. **Checked profiles** shipped with SweetSpot (see [Shared mappings](#shared-mappings)).
3. **What the player changes**: a single change only shows two values of a setting, which isn't enough on its own.
   Changing the game's own preset is what teaches: the values the game writes for its Low and its High give each
   setting's order and ends at once.
4. **The game's presets, automatically** (to be tested first, see [Must be tested](#must-be-tested)): with the game
   closed, SweetSpot writes only the game's preset setting (e.g. "Low"), opens the game to its menu, closes it and
   reads back what the game filled in, for each preset. It counts as done when the file changes and stops changing;
   it gives up after 2 minutes per launch (launchers, intro videos, shader compilation) and marks the game as "can't
   learn by itself". Shown in the graphics rows as "Learn this game (about 3 min, the game opens and closes by
   itself)", only when the game has a preset setting, because it takes over the screen.
5. **One request, only if nothing above worked**, also in the graphics rows: "To learn this game: next time, put its
   graphics preset on the lowest, close it, then do the same with the highest." For a game without presets
   (Spider-Man): "set every graphics setting to its lowest, close it, then to its highest". Choices (like ambient
   occlusion's type) still need the game's words or a checked profile.

### 2. Cost of each setting on a handheld

What makes the difference on these devices is known by the type of setting, not by the game, and setting names nearly
always say their type:

| Type (name contains) | Cost on a handheld | Visible | Optimal for Battery / Balanced / Quality |
|---|---|---|---|
| Ray tracing | Very high | Medium | Off / Off / Off |
| Shadows, global illumination, volumetrics, fog | High | Medium | Lowest / Low / Medium |
| Reflections (screen space, planar) | High | Low–medium | Off or lowest / Low / Medium |
| Ambient occlusion | Medium | Medium | The cheapest value that isn't Off / same / Medium |
| Draw distance, level of detail, foliage, crowds, traffic | Medium | Medium | Lowest / Low / Medium |
| Post-processing, particles, effects | Low–medium | Low | Low / Medium / Medium |
| Textures, texture filtering | Low (enough shared memory) | High | High / High / High (one step lower on 16 GB devices, like the Steam Deck, when the game runs out of memory) |
| Motion blur, depth of field, film grain, chromatic aberration, vignette, lens flares | Low | Taste | Off / Off / Off |
| Resolution in the game | — | — | Native: the game's own upscaler or the internal resolution does the scaling |
| Game's own upscaler (FSR, DLSS…) | — | — | Performance / Balanced / Quality mode |
| VSync | Latency | — | Off (SweetSpot sets the FPS limit) |

These are starting values, for scales and toggles. "Lowest", "Low" and "Medium" are positions in a scale learned in
step 1: Low is the second step, Medium the middle one; on a two-value scale both are the lowest. The type comes, in
order, from a checked profile, the game's own words for the setting, or the key's name; a name that matches more than
one type ("ShadowResolution", "RTReflections") takes the most expensive. Settings of an unknown type are listed under
"I don't know how to optimize these yet".

**The game's preset setting** (Unreal's overall quality, "Quality preset"): written as the game's own "Custom" value
together with the fine-tuned settings, so the game doesn't overwrite them at launch. It is never a row and never
counts for the state. If the game still overwrites a setting at launch, that row shows "set by the game", stays in
the table, and the state line says so.

Lessons from real games, applied to every game of that kind:

- In a **borderless window** the game renders at the screen's resolution and ignores its resolution settings: they are
  not written. SweetSpot knows the window mode where it is a known setting (Unreal's FullscreenMode); otherwise the
  resolution is left as it is.
- With the game's **own upscaler** on, its internal resolution setting is greyed out: not written; the upscaler's mode
  is.
- **FPS limits in the game's file** have each game's own list (45 showed as "Unlimited"): never written; SweetSpot sets
  the FPS limit itself.
- Settings with **no option in the game's menu** (hidden keys such as Galactic Racer's hardware ray tracing switch)
  are not touched.

### 3. Power limit and FPS limit

- **FPS limit** = the goal's FPS target.
- **Power limit**: starts from the device's value for the goal (Steam Deck: 6 / 9 / 12 W; ROG Ally X: 12 / 18 / 22 W)
  and becomes the lowest measured value that meets the target.

### 4. Learning from sessions

Only sessions played with the game optimized count. FPS can't show spare room, because the FPS limit caps it at the
target; so SweetSpot looks at **how much of each frame's time budget is used** (25 ms at 40 FPS) and at the GPU's
busy time and the watts used against the limit.

| Two sessions in a row agree that… | Change to the "Optimal" column |
|---|---|
| The target was missed (average below 90 %) and the processor used the whole power limit, with the device's highest still above | Power limit up one step (Ally X: 2 W; Deck: 1 W) |
| The target was missed and the GPU was busy | The most expensive setting not yet at its lowest (cost table, top first) one step down; two steps if far below target (under 75 %) |
| The target was missed but the GPU was not busy (the game is limited by the processor) | Graphics unchanged; the panel says "this game is limited by the processor, graphics settings won't help" |
| The first graphics step down didn't raise the FPS by 6 % (see below) | That setting back to where it was; the game is limited by the processor, with the same note |
| Frames used under 70 % of their budget | Power limit down one step; if already at the device's lowest, the cheapest visible setting (bottom of the cost table) one step up |
| Anything in between | Nothing: settled |

**A busy GPU doesn't prove the graphics are what's short.** On the Ally X the GPU reads busy 99 % of the time in
Star Wars Galactic Racer with the player's settings and with every setting at its lowest, and the FPS are the same
(33.5 at 15 W, 45 at 25 W); only more watts raise them. Its work is spread over about 4.5 cores, none of them full, so
no processor reading shows it either. Hence:

- **Power comes first.** A miss with the whole power limit used and the device's highest above is always a power
  step, never a graphics one; graphics steps down happen only at the device's highest limit or when the limit isn't
  fully used. One change at a time.
- **The first graphics step down is checked.** It is the most expensive one (the top row not yet at its lowest), so
  its gain is the easiest to see (shadows one step down: +10 % in Forza Horizon 6). The two optimized sessions after
  it is applied must raise the average FPS by at least 6 % over the two sessions that asked for it, at the same goal,
  FPS target and power limit. A step is only taken below 90 % of the target, so the FPS limit leaves room to show the
  gain. 6 % is above the spread of two runs of the same scene (3 % in Forza's benchmark); real sessions will be
  measured to confirm it.
- **If it doesn't**, the step is undone (the whole step, two steps if it took two) as a new recommendation, applied
  with **Apply improvement**, and the game is marked limited by the processor for that goal: no more graphics steps
  down, the note shown, and the next lower step of the FPS ladder offered as the goal's target, as when a game
  can't reach its target. At most one useless step is ever kept, and only for two sessions.
- While a step is being checked nothing else is proposed and the recommendation isn't settled. Sessions at another
  goal, target or power limit don't count; a game update or a different device cancels the check and clears the
  mark.

Two agreeing sessions and the gap between 70 % and 90 % keep it from going back and forth. After a recommendation has
been settled for three sessions, it stops changing until the game, the goal or the device does. If a game can't meet
its target with every known setting at its lowest (or it is marked limited by the processor) and the device's highest
power limit, the panel says "This game
can't reach 40 FPS on this device" and offers the next lower step of the FPS ladder as the goal's target.

How it is built (step 5 of the plan):

- **What a session records**: besides FPS and watts, the GPU's average busy time (amdgpu `gpu_busy_percent`, on both
  the Ally X and the Deck) and, when it was played optimized (the panel's state, the file and the FPS limit all agree),
  the goal, its FPS target and the power limit in Steam's profile for the game. "GPU busy" is 85 % or more; "room to
  spare" is under 70 %; "the whole power limit" is 90 % of it or more.
- **What it learns** goes in `tune.json`, per game and goal: a power limit and graphics values that replace the
  "Optimal" column's for that goal, applied by Optimize like any other. The player's own captured settings are never
  changed. Nothing is applied by itself. A learned setting the goal's preset doesn't list (curated presets may write
  only a few) is added to it, copied from another goal's entry or from the file SweetSpot reads; a setting Optimize
  couldn't write is never a candidate.
- **What the player sees**: the game's state becomes **Improvement available** (also on the library label and in the
  list), the rows just learned say "new", and the button reads **Apply improvement**. A note above the graphics says
  why: "It can look better", "To reach 40 FPS" or "Power adjustment". A processor-limited game, or one that can't
  reach its target, shows its note while it is optimized, with a button to switch to the lower goal. One
  notification per new recommendation.
- After a change, sessions count again only once it has been applied (the game is optimized again).
- **Checking a graphics step**: when the first graphics step down for a goal is recommended, `tune.json` keeps a
  pending check for it: the setting and its value before, the steps, the mean of the two asking sessions' average
  FPS (gameplay only, as sessions already are), the goal, FPS target and power limit. Once applied, the next two
  optimized sessions with the same goal, target and limit are averaged the same way and compared; under 6 % better
  undoes it and records `cpu_limited` for that goal. Later steps down and steps up (room to spare) aren't checked:
  later ones gain too little to tell from noise, and steps up can only cost FPS, which the frame budget watches.

## Making sure the game uses them

Implemented in PR #13.

- **Write only with the game fully closed**: no process of the game or its Wine prefix for 5 seconds, checked again
  right before writing.
- **Check at every launch and every close**, comparing by meaning, only the settings SweetSpot wrote. A difference is
  simply a ● row. A setting the game resets at every launch (it changed within 30 seconds of launch, twice) is shown
  as "set by the game" and no longer written.
- **A file is confirmed** once the game is seen writing it while running (for the Wine registry, by the section's own
  timestamp).
- **"Kept" vs "file unchanged"**: a game counts as optimized either way. For games SweetSpot has checked or learned the
  state line just says "Optimized"; for the rest it adds "file unchanged", because a game could override a value in
  memory.
- **Steam Cloud and updates**: the check at launch also catches a file brought back by Steam Cloud or reset by an
  update (the row turns ●). If the file moves or disappears after an update, the game goes back to **Learning**.

## Shared mappings

What a device learns stays on that device. SweetSpot also ships the mappings we checked on our own devices (a private
repository for now, published with the plugin). Later, a "Share what SweetSpot learned about this game" button may
open a prefilled GitHub issue with only setting names and their order (never paths or personal data); nothing is
uploaded automatically and nothing enters the repository without review.

## Power: applying watts on every device

Watts are applied through one backend, using the first that exists: Power Control (a separate Decky plugin, when its
power control is on: SweetSpot hands it the game's watts), SteamOS Manager (the service Steam uses: Steam Deck LCD,
ROG Ally X), or SweetSpot's own helper (ROG Ally only). With none, the power row says "set 9 W by hand in Steam's
power menu" and doesn't count for the state, because SweetSpot can't check it.

Where the values go (Dec 16, measured on the Deck LCD and the ROG Ally X): Steam keeps a performance profile and
loads it when a game opens and again after resume, so a limit set from outside (SteamOS Manager, gamescope) is
replaced a few seconds into the game (Deck: Steam's 8 W ten seconds in; in a race, 60 FPS with a 30 FPS limit).
So SweetSpot turns on Steam's per-game profile for the game ("Use per-game profile") and writes the power limit
(with SteamOS Manager) and the FPS limit there, once, the first time the game is on screen after Optimize. Steam
applies them from then on, after resume too; other games keep their own or the shared profile. Measured: 7 W and
30 FPS held in the race on the Deck, Stardew Valley kept its 8 W, 40 FPS exactly on the Ally X. If the player moves
Steam's sliders, the value is saved in the game's profile like any Steam change: SweetSpot never writes over it,
shows it as "Yours" and the game is no longer optimized until the next Optimize. Removing SweetSpot's limits turns
the game's per-game profile off (back to the shared one); removing only the watts switches the power limit off in
the game's profile. With Power Control on, the watts stay with Power Control. The first write waits until Steam has
created and loaded the game's profile, so nothing lands in the shared one (checked: the shared 60 FPS / 8 W stayed
through creating, using and removing a game's profile, with the game open or closed). Lab tries are not kept: the
saved value (or what the profile had before) goes back when the lab ends or at the next launch. Non-Steam shortcuts
have no FPS limit for now (Steam keys their profile by a 64-bit game id).

## FPS limit

Set in gamescope when the game opens, removed when it closes. Tested on the Ally X (120 → 45/40/30) and the Deck LCD.
If Steam's own framerate limit is also on (Deck), the panel says so, with a button to that menu.

## Tabs

- **Optimize**: the journey above. Nothing else on its first screen.
- **Measure**: averages of the game's sessions, the session being played (FPS, watts, temperature, live), FPS per
  session against the target, and the list of sessions (date, goal, length, FPS, watts, temperature, battery used,
  "after an update"). No manual tests: the old 2-minute lowest-watts test is gone, learning from sessions does it.
- **Compatibility**: ProtonDB rating, Proton version and launch options, crash history, the settings file under
  "Advanced".

## Copy rules

- One primary button per screen (Optimize); a disabled button says why.
- Graphics rows first; setting names and values in the game's own words when known ("Moderate", "Foliage quality"),
  never raw numbers.
- "Power limit", never "TDP". No file paths outside "Advanced".
- Status labels don't look like buttons; selection (filled radio) never looks like gamepad focus (ring).
- Restore is destructive: its own style and a confirmation.

## Owner decisions (Dec 16)

1. Graphics come first; watts and FPS are secondary.
2. GeForce Experience model: a table of the player's settings and the optimal ones, optimized / not optimized, one
   Optimize button. SweetSpot never applies anything by itself.
3. The player chooses only the goal (and optionally the FPS target or hours); SweetSpot chooses graphics, watts and
   FPS limit.
4. "Optimal" has no exceptions for taste: a differing setting is marked not optimal. (Both reviews of v8 suggested
   a "keep mine" pin; not taken, by this decision. The notification never repeats for it.)
5. It must work for any game, learning on the device, with as few player steps as possible.
6. Learned mappings stay on each device; we keep a private curated repository, published with the plugin; community
   contributions only through review, later.
7. A notice on a game's first launch says SweetSpot is getting to know it.
8. FPS ladder 30 · 40 · 45 · 60 · 90 · 120, without steps above the screen's refresh rate.
9. No manual lowest-watts test; the power limit is learned from sessions only.
10. Screens follow Panel de Control's visual language (dark cards, its blue accent, green/amber states).

## Must be tested

- **Do games fill in their settings from their own preset setting** when only the preset is written with the game
  closed? Still to test on Metro 2033 (needs its EULA accepted first) and Need for Speed; Spider-Man stores no preset.
  **Forza Horizon 6, Dec 17 (ROG Ally X):** it has no preset setting, but the same holds one level down. Its menu
  options (`<selections>`) are what SweetSpot writes; with six of them changed (Balanced → Quality) and the game
  closed, the game kept all six and recomputed only its derived `<settings>` from them (object shadows, car
  reflection detail, cubemap and shadow screen-area tests). The close check found the 22 managed settings kept.
  **Star Wars Galactic Racer, Dec 16 (ROG Ally X): yes.** Only `OverallScalabilityOption` written, game opened to its
  main menu and closed without touching any setting; the game wrote the whole preset on exit:

  | Preset written | sg.* groups | Textures | sg.ResolutionQuality | Preset after |
  |---|---|---|---|---|
  | Low | 0 | 0 | 50 | Low |
  | Medium | 1 | 1 | 75 | Medium |
  | High | 2 | 2 | 100 | High |
  | Max | 4 | 4 | 100 | (INVALID) |

  A control run (nothing changed) left the file identical, so the change is the game's. The values come from the
  game's own Low and High, so learning step 4 gives each setting's order and ends with no player input; "Max" is not
  a menu preset (it writes "(INVALID)"), so only the presets the game's menu offers are used. About 2 minutes per
  preset, most of it the intro and the warning screens.
- Frame-budget and GPU-busy readings on both devices, with the FPS limit on: they must tell spare room from a miss.
  **Dec 17, Galactic Racer (Ally X): GPU busy can't tell a processor limit.** It read 99 % with every setting at its
  lowest; the FPS didn't change (33.5 at 15 W, 44.9 vs 45.7 at 25 W) and rose only with watts. Hence the check of
  the first graphics step in "Learning from sessions". Its own "Run benchmark" only rates the device and sets the Low
  preset, so it's not a test scene; the measurements were taken at the start line of the Jakku time trial.
- The spread of the average FPS between optimized sessions of the same game at the same settings, to confirm the 6 %
  of the graphics step check.
- The cost order on a second game: Galactic Racer can't show it (its graphics don't change its FPS). **Forza Horizon
  6, Dec 17 (Ally X, its benchmark, 15 W, no FPS limit, GPU-limited)**: base 31.9 / 32.9; shadows one step down
  +3.1 FPS, environment geometry +0.7, particles +1.2. The top row saves clearly the most; geometry and particles
  are within noise.
- SteamOS Manager on the Ally X without Power Control; resume from sleep on the Ally X.
- ~~40 FPS on the Deck LCD at 60 Hz.~~ Done Dec 17: Ep I Racer on Balanced, Steam profile 40 FPS / 8 W / 60 Hz,
  steady 40.0 FPS (1% low 40.0) in a race.

## Plan (separate PRs, in this order)

1. **Graphics the game really uses** (PR #13): writing only when closed, checking at every launch and close, set by
   the game, confirmed files, Spider-Man and Galactic Racer checked. Deck tests done Dec 17 (Ep I Racer): a setting
   changed with the game closed is found at launch (notice "not optimized") and filed at close as changed outside
   the game; Optimize with the game open leaves the file untouched until the close, then takes a copy, writes it
   and shows "graphics applied".
2. **Learning and the "Optimal" column**: values and order from engine knowledge, checked profiles, the player's
   changes and the preset test; the cost table; the optimal settings per goal; "I don't know how to optimize these
   yet". Backend and tests, shown in today's panel. Backend in PR #15; the preset test ("Learn this game") and the
   column in today's panel in the next PR (screens: page "Paso 2" of the design canvas). The "Yours / Optimal" rows
   shown today come from the profile being applied (what Optimize writes); the generic optimal (get_optimal) fills
   the "don't know yet" list and the automatic profiles. Both become one table in PR 4.
3. **Power and FPS backends**: SteamOS Manager, the Steam notices. Done; the power and FPS limits moved into Steam's
   per-game profile in PR 4 (see "Watts").
4. **The new panel**: goal, table, state, Optimize, the first-launch notice, the library label, the game list.
   Done (screens: the v8 boards). Found while testing: Steam also replaces gamescope's FPS limit a few seconds after
   a game opens, so both limits now go into Steam's per-game profile (see "Watts"). Unreal games whose quality scales are known take each group from the optimal settings,
   so "Quality" never comes out below "Balanced". "Restore my settings" goes back to the copy from before the last
   Optimize and keeps the goal. Older copies are under "Advanced" (screens: the v8 "copias" boards).
5. **Learning from sessions**: the session table above, "New: …" lines, "can't reach".

Each PR's screens are drawn first and checked by a reviewer with no context; after the code, each PR is tested in real
gameplay on both devices.

## Open questions

- Whether the preset test (learning step 4) works on enough games: it works on Galactic Racer; some games only write
  their file when a setting changes. Measured on Galactic Racer (Dec 16): the game writes its file when it quits, even
  from its title screen, if it is asked to quit (Alt+F4, which Wine turns into a window close) after about 90 s;
  Steam's own close sometimes ends it before it saves (High was never saved that way), and closing at 30 s saves
  nothing. The runner asks the game to quit first and uses Steam's close only if it doesn't within a minute; a step
  that isn't saved is tried once more with a longer wait (180 s). The whole run (Low, Medium, High) took 6 min.
- How to classify settings whose name doesn't say their type (e.g. "Quality1"): left as "don't know yet" for now.
- Shared mappings: format and review process, when the plugin goes public.

## History

- **v1–v7** (Dec 15–16): a journey of states (`new`, `applied`, `playing`, `attention`, `optimized`), steps, attention
  reasons and automatic adjustments, reviewed blind seven times, with mockups; v7 added making sure the game uses the
  graphics (now PR #13).
- **v8** (Dec 16), after the owner's direction: GeForce Experience model (one table, one state, one button, nothing
  applied by SweetSpot itself); the player only chooses the goal; optimal means optimal; learning that works for any
  game on the player's device; the cost of each type of setting on a handheld; learning from sessions changes only the
  recommendation; shared mappings curated by us. Reviewed by Fable and by a reviewer with no context; applied: spare
  room measured by frame budget and GPU busy time instead of capped FPS; coverage in the state ("9 of 13 graphics
  settings"); the preset setting written as Custom and kept out of the table; three kinds of setting (toggle, scale,
  choice) and what each needs; a single player change no longer counts as learning, preset or lowest/highest instead,
  also for games without presets; the session loop needs two agreeing sessions, has a dead band and settles; a
  processor-limited game doesn't lower graphics; notifications only the first time and for new recommendations; the
  remembered goal wins over battery/plugged in; battery hours only once measured; one backup per Optimize; Steam
  Cloud, updates and a missing power backend. Screens drawn (canvas page "v8") and reviewed blind; applied: only the
  rows to change shown, the rest collapsed; the player's value marked, not the recommendation; "Improvement available"
  instead of "not optimized" after a better recommendation; Restore always visible; what Optimize does said next to
  it; "Learn this game" as the primary button with cancel and reassurance; one verb (learning); goals with a short
  difference ("40 FPS · more hours", "60 FPS · better image"); a neutral library label.
