# SweetSpot user journey: "optimize this game"

Status: **draft v3 for review** (Dec 16, 2026). Nothing here is implemented yet.
v3 applies the owner's decisions and the feedback of two blind reviews (see [History](#history)).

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

  FPS targets are also per device: they never exceed the screen's refresh rate (60 Hz on the Deck LCD, 120 Hz on the
  Ally X). These are starting values; measurements adjust them per game.
- **Chosen profile**: the one the player picked for this game. If the player changes its FPS target, battery hours or
  watts, it is shown as "Balanced · custom".
- **FPS limit**: the frame-rate cap set while the game runs; it equals the profile's FPS target.
- **Session**: one play of the game, measured in the background (average FPS, watts, temperature, battery). Only
  sessions of 5 minutes or more count; the first minutes (menus, loading) are left out of the averages.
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
  applied (or graphics marked "not editable").
- **Nothing changes until the player presses an action that says so**: *Apply and play*, *Apply without playing*,
  *Apply now* (in game), *Re-apply*, *Use these watts*, or a fix. Each one lists what it will change, and a backup of the
  game's settings is kept. By pressing it the player also agrees to what the list says will happen later, and nothing
  else:
  - the profile's watts and FPS limit are set every time the game opens (again a few seconds later and after resume
    from sleep, because Steam may reset them), and undone when it closes;
  - graphics found after the first play are applied at the next launch, if the list said so.
- **The player's own changes win.** If the player moves Steam's power slider during play, SweetSpot keeps that value
  for the rest of the session and doesn't count the session as a check.
- **Same journey on every handheld.** Device differences change what a step can do, not the steps.

## States

One state per game, computed by the backend, never by stitching flags in the UI.

| State | Meaning | Step header | Primary button |
|---|---|---|---|
| `no_game` | No game page focused and no game running | none | none (game list) |
| `new` | Nothing applied yet | ① Choose | **Apply and play** |
| `applied` | A profile is applied; no counting session with it yet | ② Play | **Play** |
| `playing` | The game is running | ② Play | none, or **Apply now** if nothing is applied |
| `optimized` | Applied, and the last counting session with these settings met the target | ③ Done | none |
| `attention` | Something needs the player's decision (reasons below) | per reason | **the fix** |

When more than one applies, the first in this order wins: `playing` > `attention` > `optimized` > `applied` > `new`.
Steps: **① Choose → ② Play 5 min → ③ Done.** Choosing and applying happen together; the play that follows is the check.

### Transitions

| Event | From | To |
|---|---|---|
| Apply and play / Apply without playing | `new`, `attention` | `applied` (and the game launches, for "and play") |
| Game opens (from the panel or anywhere else) | any | `playing` |
| Apply now (in game, nothing applied) | `playing` | stays `playing`; watts and FPS limit set now, graphics at next launch; on close → `applied` |
| Game closes, session ≥5 min, meets the target | `playing` | `optimized` |
| Game closes, session ≥5 min, misses the target | `playing` | `attention` (target missed) |
| Game closes, session <5 min, normal exit | `playing` | previous state; notice "too short" |
| Game closes abnormally (see crashes) | `playing` | previous state; on the 2nd in a row → `attention` (crash) |
| Game's settings no longer match what was applied (checked on close) | `playing` | `attention` (settings changed) |
| First session after a game update | `playing` | doesn't count as a failure (shader compilation); the next one does |
| Use these watts (after a lowest-watts test) | any | `applied` (needs a new check) |
| Change profile / Try better graphics | `optimized`, `attention` | `applied` |
| Keep the game's settings (after "settings changed") | `attention` | `applied`, profile marked custom |
| Restore backup | any | `new` (watts and FPS limit no longer set) |
| A fix fails twice in a row | `attention` | `attention`, now offering "Stay at <measured> FPS" first |

### Attention reasons

Only the first is shown; the rest are listed under it.

| Reason | Detected by | Text | Header | Buttons |
|---|---|---|---|---|
| Crash | Two abnormal exits in a row: the game process ended without the player quitting (crash signs in the Proton log, or a non-zero exit) within its first 2 minutes. A quit from the game's menu never counts | "Closed twice within a minute with Proton 9" | ② Play | **Try Proton 10** (applies it; next play checks it) |
| Settings changed | On close, the config file no longer matches what was applied | "The game changed 4 settings since you applied Balanced" | ② Play | **Re-apply** · Keep the game's |
| Watts not applied | The backend refused, or the value read back differs after re-applying | Ally: "Power Control did not accept 18 W"; Deck: "Something keeps resetting the limit to 15 W" | ② Play | **How to fix** (opens the relevant menu) |
| Target missed | The last counting session is below 90 % of the target. After a game update the text says "since the update" | "Balanced reached 42 of 60 FPS" | ① Choose | A **choice**, one preselected (below) |

**Target missed: the choice.** Three options, each with its expected result from measured data (or "estimated"):
**Lower graphics** (a profile with lower graphics, same FPS target), **More watts** (up to the device's maximum),
**Lower FPS** (to what was measured, e.g. 40). Preselected: More watts if the measured draw was at the limit and the
device has headroom; otherwise Lower graphics; otherwise Lower FPS. For games whose graphics are not editable, only
More watts and Lower FPS are offered. Choosing one applies it and goes to `applied`.

## Screen by screen

### `no_game`: pick a game

The sentence "Open a game's page in your library, or start a game" plus **recent and installed games with their
state** (new / to play / optimized / needs attention). Selecting one opens its library page and the panel follows it.

### `new`: ① choose and apply

- The four profile cards, compact: name, FPS target, power limit, estimated battery hours (tag "estimated" until
  measured). The recommended one is preselected and marked "Recommended". For games whose graphics are not editable,
  the cards show only FPS target, watts and hours.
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
  applied next time you play"; the first play counts only once they are applied.

### `applied`: ② play

- What is applied, one note per part: "Graphics ✓ · limit 9 W ✓ · 60 FPS ✓". Special cases: "Graphics: not
  editable" or "Graphics: next time you play".
- **Primary: "Play"**. Text: "Play 5 minutes or more; I'll check that Balanced holds 60 FPS."

### `playing`: in game

- With a profile applied: "Checking Balanced · 2:30 / 5:00 · 58 FPS · uses 8 W · 65 °C", a progress bar, and
  "Limit 9 W and 60 FPS set for this game". After 5 min: "Enough data. Keep playing, or close the game to see the
  result."
- With nothing applied (game started outside the panel): the profile cards and **"Apply now: 9 W and 60 FPS"**,
  saying "graphics next time you start the game" when they are editable. The session counts only from the next launch.
- Secondary: **"Find the lowest watts (2 min)"**. A session that includes this test doesn't count as a check; the panel
  says so before it starts. Its result is shown with **"Use these watts"**; nothing changes until it is pressed.
- Every later play is measured the same way, also once the game is optimized.

### After closing the game: the result

A Steam notification with the result, and the same text as a card at the top of the panel until the next play:

- Met: "✓ Balanced holds 60 FPS with limit 9 W · about 4 h 10 min of battery (measured)" → `optimized`.
- Missed: "Balanced reached 42 of 60 FPS. Open SweetSpot to choose what to change" → `attention`.
- Too short: "Session too short to check (4 of 5 min)" → state unchanged.

### `optimized`: ③ done

- Green block: **"✓ Optimized · Balanced"**, "Graphics ✓ · limit 9 W ✓ · 60 FPS ✓", and the date of the session that
  proved it.
- **No primary button.** Under "More": change profile, try better graphics (a profile with better graphics; the next play
  checks it), find the lowest watts, restore the backup from <date>, edit graphics settings by hand, set watts by hand (marks
  the profile "custom" and needs a new check).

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
   it is installed **and its power control is on**. Only one program should write the limit, so SweetSpot leaves it to
   Power Control in that case. If Power Control is installed with its power control off, it doesn't write, and the
   next backend is used.
2. **SteamOS Manager**: the system service Steam itself uses to set the limit (no administrator rights needed).
   Present on the Steam Deck LCD (3–15 W) and the ROG Ally X (up to 30 W). Expected on the Deck OLED (untested).
3. **SweetSpot's own helper**: writes the Ally's power limits directly, as a last resort.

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
for the session (see Principles).

## FPS limit

SweetSpot sets the FPS limit in gamescope, SteamOS's game compositor, when the game opens, and removes it when the
game closes. Tested on the Ally X (Fields of Mistria, 120 → 45/40/30) and on the Deck LCD (Ep I Racer, 60).
On the Ally X, Steam doesn't manage the frame rate itself, so nothing competes. On the Deck, Steam's own "framerate
limit" can also set it; when it is on, SweetSpot shows the same kind of warning as for watts.

## Must be tested before the power and FPS work ships

- SteamOS Manager on the ROG Ally X, and alongside Power Control (only one writes).
- Resume from sleep, on both devices.
- A game with a Steam per-game power profile, on both devices.
- Steam's framerate limit on the Deck together with SweetSpot's FPS limit.
- Whether Steam's power menu resets the limit on the Ally X as it does on the Deck.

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

1. "Apply without playing" exists as a secondary action and leads to `applied`, never to `optimized`.
2. The panel launches the game ("Apply and play", "Play").
3. The Power tab is removed; setting watts by hand lives under "More" and marks the profile custom.
4. On the Ally, SteamOS Manager is preferred over SweetSpot's own helper, if the Ally test matches the Deck.
5. With Steam's TDP limit on, SweetSpot warns and links to that menu; the player's slider change wins for the session.
6. Target missed offers a choice (lower graphics / more watts / lower FPS), one preselected.
7. A different Proton is suggested only after two abnormal exits in a row, never after a normal quit.
8. In game with nothing applied, "Apply now" sets watts and FPS at once; graphics at the next launch.

## Plan (separate PRs, in this order)

1. **Power and FPS backends**: the tests above, the SteamOS Manager backend, setting on open / a few seconds later /
   after resume, the Steam warnings. Validated in gameplay on the Ally X and the Deck. Ships first, so no device shows
   "watts not applied" by default.
2. **States and one primary button**: the state and recommendation functions, the transitions above, the step header,
   all screens above including the game list, the result notification and the short-session notice, the target-missed
   choice. The Power tab stays as it is until PR 3.
3. **Numbers and tabs**: one number per concept, the Power tab folded into Optimize, Measure and "More".
4. **Copy pass**: wording, jargon, translated setting values.

Before any code, each PR's screens are drawn as mockups and checked by a reviewer with no context. After the code,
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
