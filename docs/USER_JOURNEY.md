# SweetSpot design: "optimize this game"

Status: **draft v9, reviewed** (Dec 17, 2026; v8 Dec 16). Replaces v1–v8 (see [History](#history)). Partly implemented: the
graphics check in PR #13.

## Why

SweetSpot's core job is setting each game's graphics automatically, setting by setting, to get the most out of a
handheld: the fine-tuning a player can't do with the game's own Low / Medium / High presets. The power limit and the
FPS limit support that.

v1–v7 grew a flow of states, steps, attention screens and automatic adjustments. The owner chose a much simpler model,
the one GeForce Experience uses:

- **SweetSpot shows, the player applies.** One table: the player's settings next to the optimal ones. One state:
  optimized or not. One button: Optimize. SweetSpot never changes anything on its own.
- **The player decides two things: a priority** (Battery, Balanced or Quality) **and an FPS target**. SweetSpot decides
  the graphics, the watts and the FPS limit that reach them.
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

- **Goal**: the game's **priority** and **FPS target** together, written "Balanced · 60 FPS". Both are chosen per game
  and remembered for that game only (see [FPS target and priority](#fps-target-and-priority)):
  - **Priority**: *Battery* (fewest watts at your FPS), *Balanced* (a better image, still few watts) or *Quality* (the
    best image at your FPS). It says where the room left at that FPS goes: fewer watts or more graphics.
  - **FPS target**: any whole number from 20 to the screen's refresh rate, one per game. Until the player picks one
    it is **Auto** and follows the priority: Battery 40, Balanced and Quality 60 (screens under 90 Hz: 30 and 40).

  Until Dec 17 each goal came with its own FPS target (a ladder step; the backend could store another one per goal,
  but the panel never offered it). The priority keeps the old goal's name, Quality.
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
   Priority:  (•) Battery   ( ) Balanced   ( ) Quality
   Automatic FPS  [on]   40 FPS, from the priority
                                                 Yours       Optimal
   Texture quality                               High        High       ✓
   Shadow quality                                Very high   Very low   ●
   Ambient occlusion                             HBAO+       SSAO       ●
   Crowd density                                 Medium      Very low   ●
   Motion blur                                   On          Off        ●
   …8 more, 6 already optimal
   Power limit                                   15 W        12 W       ●
   FPS limit                                     none        40         ●
   [ Optimize ]
   ```

   - **The goal**: the first time, the priority is preselected from the situation (on battery: Battery; plugged in:
     Quality) and the FPS target follows it. After that, the game's own priority and FPS are remembered and win;
     plugging in or unplugging never changes them, nor the state. Changing either recomputes the "Optimal" column at
     once.
   - **Battery hours** are shown only once the console's own draw has been read for about five minutes unplugged (in whole minutes, rounded:
     from some 4 and a half), and as an estimate for a full charge
     ("≈ 3 h · on a full charge, estimated"), with what it's from: never as what's left, nor as measured.
   - **If the first session taught too little** (an unknown game where the player changed nothing), the graphics rows
     say what's needed to learn them (see [Learning](#1-learn-each-settings-values-and-order)); Optimize still applies
     the power and FPS rows.
4. **Optimize.** With the game closed, everything is applied at once, after a backup of the game's settings.
   With the game running, the power limit and FPS limit apply now; the graphics rows show "at the next launch" and
   are written as soon as the game has fully closed, because games read their settings only at startup.
5. **Play.** SweetSpot measures each session in the background. Notice at launch: "Spider-Man · Battery 40 ✓ · 12
   W".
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
| Notice at launch | First time: "Learning Spider-Man…". Later: goal and status ("Battery 40 ✓" or "not optimized") |
| Library page of the game | A small SweetSpot label in a neutral colour (it informs, it doesn't nag): "Not optimized", "Optimized · Battery 40 ✓", "Improvement available", "Learning…"; opens the panel |
| Panel, game closed or running | The table, the goal, the state, Optimize |
| Warning while playing | Once per session, when its readings of about 3 minutes average under 90% of its FPS target (not when its FPS limit is below the target): "Galactic Racer: Recent average: about 51 FPS (target 60). The average is below the target. Open SweetSpot in the ··· menu for the details." The toast can't be tapped in game, so it says where to look; from the Notifications list it opens the panel |
| Panel, after that warning, game still running | State "Doesn't reach 60" and a card: the next FPS stop below what it reaches ("Lower to 45 FPS", applied right away), why there is no "more watts" when it already runs at full power, and "Leave it" (learning sees the session at close, as always) |
| Panel, no game | The list of games with their state. A game the panel hasn't looked at yet is "Not checked" (only its graphics are known; power and FPS aren't), never "Optimized". So is one whose evaluation failed, though the panel's last look found nothing left to change |

## States

| State | When | Panel |
|---|---|---|
| **Learning** | The settings file hasn't been found yet (before the first close) | "Play once and close the game: I'll find its settings." The power and FPS rows already show, and Optimize applies them |
| **Not optimized** | At least one row differs | Only the rows to change (your value marked ●), the rest collapsed under "✓ n already optimal"; Optimize |
| **Improvement available** | The game was optimized and learning from sessions changed the recommendation | The new value explained ("there were spare FPS"), "Apply improvement" |
| **Optimized** | Every row matches | The rows collapsed under "✓ 11 already optimal", the last measured session, no primary button |
| **Graphics not editable** | The game keeps its settings where SweetSpot can't write them | Only the power and FPS rows, plus "This game's graphics can't be changed from here" |

**The first screen's summary** (Dec 29, plan block 08; a provisional design decision, taken under delegated supervision: its place and texts are still to be
validated). Optimize opens with four lines: the goal, the state (the chip's own), what's next, and why, with the FPS measured when there are any
("54 and 55 FPS of 60 in the last two sessions measured with this setup. It misses the target."). What's next only names a button that's on the screen, or something the player does:
it applies nothing. It says that the target is held only with the backend's verdict (two sessions that agree, played as the game is set up now), and while the
answer for another game, priority or target comes it says it's being checked; if it doesn't come in 15 seconds, that it couldn't be. Each pick has its own 15 seconds, though it goes back to the one
before, and what comes late for an earlier pick is dropped. "See the data" has the measurement, its source, when the last session was, where
the recommended watts come from, and what SweetSpot doesn't change here, each with why.

The panel saves the state it computed, so the library label, the game list and the launch notice say the same as the
panel. The panel's tabs are Optimize, Measure (read-only since Dec 18: no power controls; watts and FPS are set by
Optimize, or by hand in Steam's Performance menu) and Compatibility.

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

| Type (name contains) | Cost on a handheld | Visible | Starting value for Battery / Balanced / Quality |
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
| Game's own upscaler (FSR, DLSS…) | — | — | Its Performance / Balanced / Quality mode |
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

- **FPS limit** = the FPS target.
- **Power limit**: starts from the device's value for the priority (Steam Deck: 6 / 9 / 12 W; ROG Ally X: 12 / 18 /
  22 W), scaled by the FPS target against the priority's default FPS (45 instead of 60: three quarters), within the
  device's range; then learning from sessions moves it.

### 4. Learning from sessions

Here a goal's learning is kept per priority and **FPS stop** (the ladder value at or above the target: see
[FPS target and priority](#fps-target-and-priority)); "the goal" below means that pair.

Only sessions played with the game optimized count. FPS can't show spare room, because the FPS limit caps it at the
target; so SweetSpot looks at **how much of each frame's time budget is used** (25 ms at 40 FPS) and at the GPU's
busy time and the watts used against the limit.

| Two sessions in a row agree that… | Change to the "Optimal" column |
|---|---|
| The target was missed (average below 90 %) and the processor used the whole power limit, with the device's highest still above | Power limit up one step (Ally X: 2 W; Deck: 1 W) |
| The target was missed and the GPU was busy | The most expensive setting not yet at its lowest (cost table, top first) one step down; two steps if far below target (under 75 %) |
| The target was missed, and neither the GPU nor the power limit explains it | Nothing changes; the panel says "cause not known yet". It could be the processor, the game's own limit or that scene: nothing SweetSpot reads tells them apart (block 01) |
| The first graphics step down neither raised the FPS by 6 % nor brought them to the target (see below) | That setting back to where it was, with the same note: lowering the graphics didn't help |
| The target held, smoothly and measured, with the GPU busy under 70 % of the time | Power limit down one step; if already at the device's lowest, the cheapest visible setting (bottom of the cost table) one step up |
| It stopped holding after one of those | That goes back first, whatever the cause; watts that didn't hold aren't offered again until the game is updated |
| It nearly reached it (90 % to 98 %), it stutters, or its smoothness can't be told | Nothing is spent and it isn't settled |
| Anything in between | Nothing: settled |

**Smoothness first (block 01).** Whether a session held its target, and how smoothly, has one answer for the whole
plugin: [the performance verdict](EVIDENCE.md#the-performance-verdict-block-01). Two sessions agree only if they were
played the same way (target, limits, graphics, build, plugged in or not). A settled recommendation is looked at again
when two sessions no longer hold, or when it's played another way: one that
nobody knows how it was played isn't that. "Limited by the processor", below, reads "cause not
known yet" since block 01.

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
  FPS target and power limit. Each session's FPS are the ones its verdict went by ([EVIDENCE](EVIDENCE.md)): with two readers, the median of all of them
  could move with who measured longer. A step is only taken below 90 % of the target, so the FPS limit leaves room to show the
  gain. 6 % is above the spread of two runs of the same scene (3 % in Forza's benchmark); real sessions will be
  measured to confirm it.
- **It's judged only if nothing else that Optimize writes changed** since the sessions that asked for it. If one of its settings is the player's by now, or
  another one was changed, the check is let go, and the step is said neither to help nor not to.
  What's changed in the game's own menu in a setting Optimize doesn't write isn't noticed.
- **What the game writes by itself takes no step**, for Optimize doesn't write it, and a check of it is let go. Leaving it out is no reason to ask for more
  power, nor to say that the target can't be reached, unless the game's file is known to have it at its lowest.
- **Settings that go together** (one name in the menu for several, or a group Unreal keeps twice) take a step only if all of them have the same
  value now and it moves them all alike: that's also what they go back to. If not, or if one is the player's or set by the game itself, they're
  left as they are, neither lowered nor raised. While some of what's left out could still go down, a busy GPU isn't answered with more power, nor
  with "it can't reach it": the next setting that can goes down, or nothing is proposed.
- **If it doesn't**, the step is undone (the whole step, two steps if it took two) as a new recommendation, applied
  with **Apply improvement**, and the game is marked limited by the processor for that goal: no more graphics steps
  down, the note shown, and the next lower stop of the ladder offered as the FPS target, as when a game
  can't reach its target. At most one useless step is ever kept, and only for two sessions.
- While a step is being checked nothing else is proposed and the recommendation isn't settled. Sessions at another
  goal, target or power limit don't count; a game update or a different device cancels the check and clears the
  mark. In the new version of the game the first step down is checked again, also if one had helped before.
- After an update, a note seen in the version before isn't shown, from the first look at the game and with nothing played. It's only not shown:
  it stays kept, and if that version is put back with nothing played in between, it's shown again. Only what's known: with no version kept,
  or none to be read now, it's shown. And nothing kept says which version the other notes are of (it can't reach its target; a cause nobody
  looked at): if an earlier SweetSpot left one there after a session in the new one, it's shown, till it's replaced. Now that session takes them out.
  With the way back still on offer, its card says what was compared only if all of it is known (the setting, and its FPS before and after);
  else it only says that the settings marked new go back to their previous values.

Two agreeing sessions and the gap between 70 % and 90 % keep it from going back and forth. After a recommendation has
been settled for three sessions, it stops changing until the game, the goal or the device does. If a game can't meet
its target with every known setting at its lowest (or it is marked limited by the processor) and the device's highest
power limit, the panel says "This game
can't reach {target} FPS on this device" and offers the next lower stop of the ladder as the FPS target.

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
  reach its target, shows its note while it is optimized, with a button to lower the FPS target to the next stop. One
  notification per new recommendation.
- After a change, sessions count again only once it has been applied (the game is optimized again).
- **Checking a graphics step**: when the first graphics step down for a goal is recommended, `tune.json` keeps a
  pending check for it: the setting and its value before, the steps, the mean of the two asking sessions' average
  FPS (gameplay only, and the readings each was judged by: `by`), the goal, FPS target and power limit. Once applied, the next two
  optimized sessions with the same goal, target and limit are averaged the same way and compared; under 6 % better
  undoes it and records `cpu_limited` for that goal. Later steps down and steps up (room to spare) aren't checked:
  later ones gain too little to tell from noise, and steps up can only cost FPS, which the frame budget watches.
- **What an earlier version kept**: its votes and checks have the median of all of a session's readings, and don't say so (the ones from now on have
  `by: "verdict"`). With one reader it's the same figure, and nothing changes. An old vote still counts, and a step that comes from one, or a check that was already
  going on, is checked as before: sessions with a single figure count, and one whose two figures differ isn't put next to it. What an old vote measured with two readers can't be told
  from it, so that one check may start from the wrong figure.
- **Sessions with one reader each** are compared as they always were, also if it was gamescope in one and Power Control in another: the averages of both are taken as comparable.

## FPS target and priority

Decided Dec 17 (owner): the FPS target is free and separate from the priority. With the FPS fixed, two things are
left to trade: the image and the battery. The priority says how; the FPS target is whatever the player wants.

**What each priority does.** It sets where the graphics start (the cost table's columns) and what learning does
with room to spare. Misses are the same for all three: power first, then graphics down (with the check of the first
step).

| Priority | Graphics start at | Room to spare goes to | Ceiling for graphics |
|---|---|---|---|
| Battery | lowest | fewer watts; graphics up only at the device's lowest power | the Battery column |
| Balanced | low | graphics up first, then fewer watts | the cost table's **Medium** for each setting |
| Quality | medium | graphics up first; fewer watts only when graphics reach their ceiling | each setting's highest |

So the three differ after learning too: Battery saves every watt it can, Balanced spends spare room on the image up
to Medium and then saves watts, Quality spends it all on the image. "Graphics up" raises the cheapest visible setting
first (bottom of the cost table), as today. The ceiling never includes ray tracing or the taste rows (motion blur
and the others stay Off), and textures stay as in the cost table; settings SweetSpot doesn't know aren't counted.
When Balanced or Quality miss the target after raising graphics, the last setting raised goes back first, before the
power and graphics-down rules (so they don't trade a raise for a cut elsewhere).

**The FPS target.**
- Any whole number from 20 to the screen's refresh rate, **one per game** (not per priority). Steam's per-game FPS
  limit applies it, as today.
- **Automatic FPS** (on until the player turns it off): it follows the priority (Battery 40, Balanced and Quality 60;
  screens under 90 Hz: 30 and 40), also when the priority changes. A game not in use yet starts at its profile's own FPS, when there's one for this very
  console (docs/design/b05). Off, the player's number stays when the priority
  changes. Turning it on again goes back. Taking a "can't reach" or "processor" offer sets the number (it's the
  player's choice).
- **Smoothness.** A screen without variable refresh rate (Steam Deck) shows a target that doesn't divide its refresh
  rate unevenly. Where Steam takes a refresh rate for the screen (Deck LCD 40–60 Hz, OLED 45–90 Hz), SweetSpot asks
  for the lowest whole multiple of the target in that range: 47 FPS at 47 Hz, 25 at 50 Hz, 40 at 80 Hz on the OLED.
  It's only asked for along with an FPS limit of SweetSpot's, so one the player set, or one that waits, may have another; and
  Steam may use another one (20 FPS on the LCD, "Must be tested"). With the
  limit removed, the screen's top is asked for if SweetSpot's power limit stays in the game's profile; if not, the game goes
  back to the profile that every game shares. Where no multiple fits (LCD 31–39 FPS) the control shows one line saying so and suggesting, with no promise,
  which FPS run smoothly (owner decision 12). Screens with variable refresh rate (Ally X,
  48–120 Hz) need nothing. The rate that suits the target is only said where SweetSpot may set it: not in games added by hand, that Steam has no FPS limit for.
- **Another console.** A target kept on one with a faster screen counts, and shows, as the most this one's can do. The one kept isn't changed: it's back on that console.
- **Lower offers** ("can't reach", "processor"): the next stop of the ladder below the target (60 → 45, 50 → 45, 40 →
  30). Below 30 there's no stop: the note shows without a button.

**What learning is kept by** (block 03): the priority, the exact FPS target, the screen, the resolution and the charger, e.g.
"equilibrado@=46|own|1920x1080|bat" in tune.json. Each has its own learned watts and graphics, votes, check of the first
step, what limits it and what's settled, so what's recommended may change on docking or plugging in. Nothing is applied by
that: the panel shows it and the player decides. The player's own values stand everywhere.

Not learned there yet, it starts from an estimate, and says so in the game's state:

1. The same target elsewhere: the likest place (screen, then resolution, then charger), **without the margin spent there**.
2. What was learned before block 03 (kept by FPS stop, so 46 and 60 were one), as it was being used.
3. A higher target, with its watts scaled.

Values only: no votes, no mark of what limits it, no limit that didn't hold, nothing settled nor verified. It stops being an
estimate when something is learned there. An update of the game starts that place's learning over: also whether lowering the graphics helps there, that's checked again, and what was told of it. What was learned stays, to start from. Another console's isn't
used. What an earlier SweetSpot learned is never changed, so going back to it finds it as it left it (and it doesn't see
what was learned since). The ladder (30 · 40 · 45 · 60 · 90 · 120) is still what lower targets are offered from.

**Starting watts.** The device's value for the priority (Steam Deck: 6 / 9 / 12 W; ROG Ally X: 12 / 18 / 22 W) is for
its Auto target; another target scales the part above the device's lowest: W = lowest + (W₀ − lowest) × target /
auto target, rounded to the device's step (1 W / 2 W) and kept within its range. Learning moves it from there.

**Existing data moves over once** (a version mark in the settings, so it runs one time): each old goal becomes its
priority (Battery → bateria, Balanced → equilibrado, Quality → imagen; the old fourth preset, Performance, → bateria)
at its stop. A player FPS target already stored for the game's current goal becomes the game's FPS target; otherwise
Auto. The keys are renamed in tune.json, sessions, the lab and the battery log. Curated and automatic profiles keep
their three presets as the three priorities' starting graphics and watts (Quality → Image; a curated profile's own
values win over the cost table, as today); a profile's own FPS target is ignored: the game's FPS target rules.

**Panel** (screens: canvas page "v9"). The goal card has **Priority** (three choices: Battery "fewest watts",
Balanced "good image, moderate use", Image "best image", and one line under them: "At the same FPS, Battery uses the
least; Image raises the graphics even if it uses more") and an **Automatic FPS** switch ("40 FPS, from the
priority"). Turned off, one slider appears: "FPS target", 20 to the refresh rate, left/right by 1 (one focus stop on
the gamepad, no tick marks). Changing anything recomputes "Optimal" at once. A note under the FPS says what follows
from it: "at these FPS, the game can look smooth with the screen at 47 Hz" (Deck; 50 Hz for 25 FPS): which one suits them, never that it's set or will be, or "may stutter on this screen: none of its
refresh rates is a multiple of these FPS; 30 or 40 FPS can look smooth" (Deck LCD at 31–39 FPS, where no multiple fits). The header says the state and, under it,
"Balanced · 50 FPS", plus "reaches 46" when a processor-limited game misses its target; the processor note's button
("Lower to 45 FPS") says it turns Automatic FPS off; it sets the game's FPS limit right away (since Dec 18; with Power Control's Auto-TDP, its FPS target too), the power limit waits for Optimize. A session whose FPS limit changed while playing doesn't count for learning. Notices, the library label ("Optimized · 50 FPS"), the list and the
Measure tab's sessions (columns Date, Goal, Average FPS, Use) always write "FPS".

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
- **Measure** (design v11, Dec 18; read-only): a line saying Optimize sets watts and FPS (Steam's Performance menu
  to change them by hand); the session being played (FPS against the target, watts, processor temperature, battery
  left at this rate; saved after 5 min); the sessions at the current priority and FPS target (minutes-weighted
  averages, battery life on a full charge = capacity ÷ average draw, one bar per session against the target, a
  "rough estimate" note under an hour); and the finished sessions in four columns (date, priority · target, average
  FPS, draw), each opening to length, worst moments, temperature and battery used, crashes in red with a link to
  Compatibility. No manual tests and no power controls: the lab and the watts slider are gone.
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
3. ~~The player chooses only the goal (and optionally the FPS target or hours)~~ Superseded by 11 (Dec 17): a
   priority and an FPS target. Choosing by hours is dropped for now. SweetSpot chooses graphics, watts and FPS limit.
4. "Optimal" has no exceptions for taste: a differing setting is marked not optimal. (Both reviews of v8 suggested
   a "keep mine" pin; not taken, by this decision. The notification never repeats for it.)
5. It must work for any game, learning on the device, with as few player steps as possible.
6. Learned mappings stay on each device; we keep a private curated repository, published with the plugin; community
   contributions only through review, later.
7. A notice on a game's first launch says SweetSpot is getting to know it.
8. FPS ladder 30 · 40 · 45 · 60 · 90 · 120, without steps above the screen's refresh rate. Since Dec 17: the FPS
   control's stops, what learning is kept by, and the lower offers.
9. No manual lowest-watts test; the power limit is learned from sessions only.
10. Screens follow Panel de Control's visual language (dark cards, its blue accent, green/amber states).
11. (Dec 17) The FPS target is any number and separate from the priority (Battery · Balanced · Image), both per game;
    see [FPS target and priority](#fps-target-and-priority). Replaces "the player chooses only the goal".
12. (Dec 17) On the Steam Deck, SweetSpot asks Steam, with the FPS limit, for the lowest whole multiple of the FPS target that
    its screen allows (25 FPS → 50 Hz, OLED 40 FPS → 80 Hz) instead of warning about stutter; the warning stays only
    where no multiple fits (LCD 31–39 FPS). Found by the blind review of the code (the OLED's Battery 40 FPS ran at
    90 Hz).
13. (Dec 18) An in-game warning must lead somewhere: its text says where to look, and the panel keeps its proposal
    while the game is open (design v10). The hours warning is removed with the hours goal.

## Must be tested

- **Do games fill in their settings from their own preset setting** when only the preset is written with the game
  closed? Still to test on Need for Speed (it opens through the EA app, which needs the player's account; no
  settings file yet on the Ally X); Spider-Man stores no preset.
  **Metro 2033 Redux, Dec 19 (ROG Ally X): no.** Only `r_quality_level` written (3 → 1): its menu showed Medium, the
  game kept the value on exit and moved no other `r_*` setting, so each one must be written. Its options live in
  `user.cfg`; values matched against its menu so far, for a future checked profile: quality 0 Low, 1 Medium, 3 Very
  High; `r_af_level` 0 4X, 1 16X; `r_blur_level` 0 Off, 1 Normal; tessellation takes two keys (`r_dx11_tess` 1 with
  `r_tess_ss` 0 Normal, 1 High); `r_upscaler_type` 1 4A TSR; the menu hides SSGI on Low. Detection misses
  `r_af_level`, `r_dx11_tess`, `r_tess_ss` and `r_ssgi`.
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
- FPS targets that don't divide the refresh rate (50 at 120 Hz on the Ally X, 47 and 55 on the Deck LCD): Steam's
  per-game profile keeps any whole number (not snapped to a step); the Deck's refresh rate set to a multiple of the target;
  steady frame times in a race.
  **Dec 19, Deck LCD (Ep I Racer, 3 W):** Steam sets the screen to what SweetSpot asks: 21 FPS at 42 Hz, 24 at 48, 25 at
  50, 40 at 40, 47 at 47, read from gamescope; 25, 40 and 47 measured steady for 5 s. Only 20 FPS differs: Steam runs
  it at 60 Hz, not 40, which is also a whole multiple. Still to test: 50 on the Ally X and 55 on the Deck.
- 20 FPS on the Deck: worth offering? **Dec 19 (Deck LCD, Ep I Racer, 3 W): it holds**, 20.0 FPS with every half second
  at 20 in a race. Whether it feels playable is for a player to say.
- ~~40 FPS on the Deck LCD at 60 Hz.~~ Done Dec 17: Ep I Racer on Balanced, Steam profile 40 FPS / 8 W / 60 Hz,
  steady 40.0 FPS (1% low 40.0) in a race.

## Settings left alone (design v13, Dec 20)

- Settings without a known optimal go in a fold, "8 no los toco: mira por qué", each under its reason: no effect right
  now (needs ray tracing, which is off), up to you (changes the style), or not understood. Those the profile sets are in
  the table, never here.
- A game whose settings are found but can be neither optimized nor learned says "Gráficos: a mano" and what to do;
  Optimize still sets power and FPS.
- A profile generated on the device never replaces a bundled one checked in the game's menu.
- Diablo IV (Battle.net, Ally X, Dec 20): it keeps its settings in quotes and drops a value without them. With the
  quotes kept, the game rewrote its file at start and kept 28 of 28.

## Any new game (design v14, Dec 20, approved)

Goal: a player who has just downloaded any game can optimize it. Measured on public settings files of 22 of Steam's 30
most played games: 0.1.4 finds the right file in 12 and really changes the graphics quality in 4. The same files are
measured again after each step:

1. **Reversed settings and resolution lowered twice.** A name that says "cheaper when on" (cheap, half, disable...)
   is left alone unless its scale was learned. One owner of the resolution: if the game already renders below its
   resolution, Battery doesn't lower it again, and it never draws more pixels than the player had.
2. **More games read**: quality words with prefixes; wait for the known settings file instead of taking another.
   A file with fewer than three graphics settings is only taken from the place the index knows. The wait ends after
   two played closes, or at once if the game's own file is there but can't be read. After it: 5 of 22 (Red Dead
   Redemption 2, 25 settings). Cyberpunk 2077 doesn't write its file at the title screen (checked up to 139 s).
3. **Resolution through Steam's per-game setting: dropped.** Measured Dec 20 on the Ally X in Forza Horizon 6's
   benchmark race (15 W, GPU 99 %, two races each): 33.0/33.4 FPS at 1080p and 34.7/33.1 at 720p with the game's FSR;
   30.7/28.9 and 29.5/28.8 without it. Forza's own report keeps saying 1920x1080: a game that saves its resolution can
   ignore Steam's, so it isn't a setting for any game.
4. **Formats of Cyberpunk 2077, GTA V and Valve.** Cyberpunk's file lists the values each setting takes, so its scales
   come from the file itself. Valve's is read for any game. After it:
   the graphics quality of Cyberpunk changes too, 6 of 22. GTA V Legacy isn't one of the 22 (Enhanced is).
   **Cyberpunk 2077 in the game, Dec 20 (Ally X, 13 W, its own benchmark, 1080p):** 13.9 FPS as it came (its "Ray
   Tracing: Low" preset), 24.9 after Optimize in Balanced; the 27 settings kept, its menu shows "Custom". It writes its
   file only when leaving its settings screen, so that is what the panel asks for.
   **Online games are treated like any other** (owner's decision, Dec 20): their graphics are written too. A block
   for them was tried (#64) and removed.
5. **Catalogue** of what each game's numbers mean: first inside the plugin (GTA V Legacy; then Counter-Strike 2 and
   Deadlock from their own menus and preset files, Warframe from its wiki, Rust from two guides that agree. Not yet:
   Apex, Rainbow Six Siege, Battlefield 6, Overwatch 2 and GTA V Enhanced, whose public sources are thin or disagree;
   they need the menu changed level by level in the game), then online, fetched whole. Only values and their order, never which file to write. A value the game's
   menu doesn't have is left alone, and a setting that is lowered is never raised.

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
   shown today come from the profile being applied (what Optimize writes); the generic optimal is learning's reference
   (`_optimal_table`) and fills the "don't know yet" list. `get_optimal` answers with the same rows as the preview, since they
   come from the same entries. The panel draws the preview's; of `get_optimal` it takes what isn't known yet and what's left alone.
3. **Power and FPS backends**: SteamOS Manager, the Steam notices. Done; the power and FPS limits moved into Steam's
   per-game profile in PR 4 (see "Watts").
4. **The new panel**: goal, table, state, Optimize, the first-launch notice, the library label, the game list.
   Done (screens: the v8 boards). Found while testing: Steam also replaces gamescope's FPS limit a few seconds after
   a game opens, so both limits now go into Steam's per-game profile (see "Watts"). Unreal games whose quality scales are known take each group from the optimal settings,
   so "Quality" never comes out below "Balanced". "Restore my settings" goes back to the copy from before the last
   Optimize and keeps the goal. Older copies are under "Advanced" (screens: the v8 "copias" boards).
5. **Learning from sessions**: the session table above, "New: …" lines, "can't reach".
6. **FPS target and priority**: the two rows, data per priority and FPS, the move of existing data, Image's "graphics
   up first". Screens first, reviewed blind.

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
- **v9** (Dec 17), after the owner asked why the FPS target couldn't be chosen and what Balanced 60 and Quality 60
  differ in: the goal becomes a priority (Battery, Balanced, Image) and a free FPS target, both per game. Reviewed
  blind; applied: Balanced gets its own rule (spare room on the image up to Medium, then watts) so it differs from
  Battery; learning kept by FPS stop, not by every number; starting watts scaled above the device's lowest; one FPS
  target per game with Auto reachable on the gamepad; the Deck's refresh rate set to the target and a stutter line
  where it can't be; migration of player targets, Performance and curated profiles spelled out; Image's ceiling and
  the undo of the last raise on a miss; lower offers at the edges. Screens (canvas "v9") reviewed blind; applied: Auto became a
  switch and the number one slider (no tick marks, which read as the steps), priority lines that say the trade-off
  at the same FPS, "FPS" written everywhere, the state line shows when the target isn't reached, warnings say what
  runs smoothly, the processor button says it turns Auto off, session columns renamed.
