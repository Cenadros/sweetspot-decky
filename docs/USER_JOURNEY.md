# SweetSpot user journey: "optimize this game"

Status: **draft v2 for review** (Dec 16, 2026). Nothing here is implemented yet.
v2 applies the feedback of a blind review of v1 (see [Changes from v1](#changes-from-v1)).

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

## Words used in this document and in the UI

- **Profile**: one of four bundles, *Battery*, *Balanced*, *Performance*, *Quality*. Each has graphics settings, a
  **power limit in watts** and an **FPS target**. Watts are **per device** (Balanced is 9 W on a Steam Deck and 18 W on
  an ROG Ally X by default), because each handheld has its own range (Deck 3–15 W, Ally X up to 30 W).
- **Chosen profile**: the one the player picked for this game, optionally customized (FPS target, battery hours).
  The UI never says "goal", "preset" or "recommendation" for it.
- **FPS limit**: the frame-rate cap set while the game runs; it equals the profile's FPS target.
- **Session**: one play of the game, measured in the background (FPS, watts, temperature, battery). Only sessions of
  5 minutes or more count, because the first minutes are menus and loading.
- **Graphics settings**: the game's own settings, which SweetSpot edits in its config file while the game is closed.
  For some games this is not possible: **unknown yet** (found after the first play) or **not editable** (the game
  stores them in a format SweetSpot can't change).
- **Lowest-watts test**: an optional in-game test that lowers the watts step by step to find the lowest that keeps the
  FPS target. Called "the lab" in the current UI.

## Principles

- **One screen answers "what now?".** The first tab shows the game's state, a step header and **at most one primary
  button**. Everything else is secondary, collapsed, or on another tab.
- **A disabled button always says why** on the same line.
- **One number per concept, everywhere** (see [Numbers](#numbers-one-source-of-truth)).
- **One recommendation, everywhere.** The backend computes it once; every tab shows the same one.
- **"Optimized" means a session with the current settings met the target.** Graphics, watts and FPS limit are all
  shown, and the state shown is the worst of them.
- **Nothing changes until the player presses an action that says so**: *Apply and play*, *Apply without playing*,
  *Re-apply*, or a fix button. Each one shows what it will change, and a backup of the game's settings is kept. After
  that, the profile's watts and FPS limit are applied every time the game opens, and undone when it closes.
- **Same journey on every handheld.** Device differences change what a step can do, not the steps.

## States

One state per game, computed by the backend, never by stitching flags in the UI. When more than one applies, the
first in this order wins: `playing` > `attention` > `applied` > `new`. `optimized` is `applied` plus a passing
session.

| State | Meaning | Step header | Primary button |
|---|---|---|---|
| `no_game` | No game page focused and no game running | — | none (game list) |
| `new` | Nothing applied yet | ① Choose | **Apply and play** |
| `applied` | A profile is applied; no 5-min session with it yet | ② Play | **Play** |
| `playing` | The game is running | ② Play | none (live progress) |
| `optimized` | Applied, and the last session with these settings met the FPS target | ③ Done | none |
| `attention` | Something needs a decision (reasons below) | the step it sends you back to | **the one fix** |

Steps: **① Choose → ② Play 5 min → ③ Done.** There is no separate "Optimize" step any more: choosing and applying
happen together, and the play that follows is the check.

`attention` reasons, in this order (only the first is shown, the rest listed under it):

| Reason | Detected by | Text | Button and what it does |
|---|---|---|---|
| Crash | The game closed within its first minutes (any length counts) | "Closed after 40 s with Proton 9" | **Try Proton 10**: sets it; next play checks it |
| Settings drifted | After a session, the config file no longer matches what was applied | "The game changed 4 settings since you applied Balanced" | **Re-apply** (secondary: keep the game's) |
| Watts not applied | The power backend refused or is missing | Backend-specific, e.g. Ally: "Power Control's power limit is off"; Deck: "Steam's power menu is overriding the limit" | **How to fix** (opens the right menu) |
| FPS dropped after an update | The game's Steam build changed and FPS fell >10 % against sessions on the old build | "Since the last update Balanced dropped from 60 to 48 FPS" | **Measure again**: next play replaces the old result |
| Target missed | The last session with these settings is below 90 % of the FPS target | "Balanced reached 42 of 60 FPS" | **One fix**: the backend picks the profile with the best image that its data says will reach the target (e.g. Battery at 60 FPS), or, if none, lowers the target to what was measured. Applies it; next play checks it |

Sessions shorter than 5 minutes don't change the state (except crashes), but the panel says so after the game closes:
"Session too short to measure (4 of 5 min)". Today they are discarded silently.

## Screen by screen

### `no_game`: pick a game

Today: one sentence ("open a game page and come back"). Proposed: the same sentence plus **recent and installed
games with their state** (new / to play / optimized / needs attention). Selecting one opens its library page and the
panel follows it.

### `new`: ① choose and apply

- The four profile cards, compact: name, FPS target, power limit, estimated battery ("estimated" tag until measured).
  The recommended one is preselected and marked "Recommended".
- **"Customize"** (collapsed): FPS target and battery hours, for players who want something the four profiles don't
  give. A customized profile is labelled "Balanced · custom".
- **Primary: "Apply and play"**. Confirmation: "Balanced on Hades: graphics (8 settings), limit 9 W, 60 FPS. A backup
  of your current settings is kept." Then it applies and launches the game.
- Secondary: **"Apply without playing"**, which applies the same and leads to `applied`.
- Graphics not editable: one line, "I can't change this game's graphics, but I can set its FPS limit and watts", and
  the button becomes "Apply 9 W and 60 FPS and play".
- Graphics unknown yet: "I'll find this game's graphics settings when you close it, and apply them next time". The
  first play applies watts and FPS only.

### `applied`: ② play

- What is applied, with a tick or a note per part: "Graphics ✓ · limit 9 W ✓ · 60 FPS ✓". For the special cases:
  "Graphics: not editable" or "Graphics: after this play".
- **Primary: "Play"**. Text: "Play 5 minutes or more; I'll check that Balanced holds 60 FPS."

### `playing`: measuring

Opened during play, the panel shows:

- "Checking Balanced · 2:30 / 5:00 · 58 FPS · uses 8 W · 65 °C", with a progress bar.
- "Limit 9 W and 60 FPS applied for this game."
- Secondary: **"Find the lowest watts (2 min)"**. A session that includes this test doesn't count as a check; the panel
  says so before it starts.
- After 5 min: "Enough data. Keep playing, or close the game to see the result."
- Every later play is measured the same way, also once the game is optimized; that is how drift, crashes and drops
  after updates are noticed.

### After closing the game: the result

One card, then the new state:

- Met: "✓ Balanced holds 60 FPS with limit 9 W · about 4 h 10 min of battery (measured)" → `optimized`.
- Missed: "Balanced reached 42 of 60 FPS" → `attention` with its one fix.
- Too short: "Session too short to measure (4 of 5 min)" → state unchanged.

### `optimized`: ③ done

- Green block: **"✓ Optimized · Balanced"**, "Graphics ✓ · limit 9 W ✓ · 60 FPS ✓", and the date of the session that
  proved it.
- **No primary button.** Under "More": change profile, try a better image (applies the next profile up; the next play
  checks it), lowest-watts test, restore the backup from <date>, edit graphics settings by hand, set watts by hand
  (marks the profile "custom").

## Numbers: one source of truth

| Concept | Name in the UI | Comes from | Shown on |
|---|---|---|---|
| Power limit | "limit 9 W" | The profile, or the lowest-watts test | Optimize, result card |
| Processor draw | "uses 8 W" | Session average | Measure, `playing`, result card |
| Device draw | never shown as watts | Battery discharge (screen, memory… included) | Only as battery hours |
| Battery hours | "≈ 4 h 10 min" + measured/estimated | Measured sessions, else an estimate | Profile cards, result card, Measure |

Today the Power tab shows the device's draw in watts next to the limit, which reads as a contradiction (20 W vs 26 W).
It will show hours only. Short peaks above the limit are normal; the UI shows the average draw and never "27.8 of
25 W".

**Recommendation**: one backend function returns the profile, its watts and FPS target, and the reason ("measured:
holds 60 FPS with the least watts" / "estimated: no data yet"). The Optimize tab, Measure and the attention fixes all
use it; Measure keeps the history per profile but no longer recommends on its own.

## Power: applying watts on every device

Applying watts becomes automatic, behind one backend interface, using the first that exists:

1. **Power Control**, the separate Decky plugin some ROG Ally owners use (called "Panel de Control" in Spanish), when
   it's installed and its power limit is on. Only one program should write the limit, so SweetSpot leaves it to Power
   Control when present.
2. **SteamOS Manager**, the system service Steam itself uses (no administrator rights needed). Present on the Steam
   Deck LCD (3–15 W) and on the ROG Ally X (up to 30 W).
3. **SweetSpot's own helper**, which writes the Ally's limits directly, as a last resort.

What was measured on the Steam Deck LCD on Dec 16, with Steam's own power menu ("TDP limit" toggle and slider):

| Event | What happened |
|---|---|
| SweetSpot sets 10 W, no game running | Applied at once and kept |
| Game opens | Steam left the limit alone |
| SweetSpot sets 11 W, then 7 W, during play | Applied and kept, also with Steam's TDP limit on |
| Game closes | Steam resets it: to the maximum with its TDP limit off, to its own slider value with it on |
| Player turns Steam's TDP limit on or off | Steam writes its own value |

So SweetSpot applies the profile's watts when the game opens, again a few seconds later and after resuming from
sleep, and lets Steam restore its own value when the game closes. Steam's slider doesn't show values set by others
(it said 11 W while the limit was 9 W), so when Steam's TDP limit is on, the panel warns: "Steam's power menu shows its
own value; this game uses 9 W", with a button to open that menu.

**Must be tested before this ships** (prerequisites of the power PR): SteamOS Manager on the ROG Ally X; resume from
sleep on both; a game with a Steam per-game power profile; and Power Control installed alongside SteamOS Manager on the
Ally (to confirm only one writes).

## Tabs after the change

- **Optimize** (today "Profile"): the journey above. Nothing else on its first screen.
- **Measure**: session history, the lowest-watts test, battery hours per profile (moved from today's Power tab).
- **Game**: Proton and launch options, crash history, known issues as a checklist, the settings file under
  "Advanced".
- **Power** is removed as a tab: the limit is part of the profile and shown on Optimize; setting watts by hand moves
  under "More".

## Copy rules

- At most one primary button per screen; a disabled button says why.
- Status labels don't look like buttons.
- No raw values: "1" becomes "Medium"; no file paths outside "Advanced"; no word broken mid-line.
- One language per screen: setting names are translated, or kept in the game's own words, never mixed.
- No jargon on the first screen: "watts" and "limit", not "TDP"; "FPS limit" stays.
- "Only affects this game" is said once, in the apply confirmation, not under every tab.

## Open questions for the owner

The blind reviewer's view is given for each; the owner decides.

1. **Allow "Apply without playing"?** Reviewer: yes, as a secondary button; it must lead to `applied`, never to
   `optimized`. (v2 already does this.)
2. **Launch the game from the panel?** Reviewer: yes; with a gamepad, a button that only explains is a dead step.
3. **Remove the Power tab?** Reviewer: yes, with "set watts by hand" under More, marking the profile "custom".
4. **On the Ally, prefer SteamOS Manager over SweetSpot's own helper?** Reviewer: yes if the Ally test matches the
   Deck: one backend that needs no administrator rights, on both devices.
5. **Steam's TDP limit on?** Reviewer: warn, with a button to open that menu, and re-apply after Steam writes; don't
   force the player to turn it off.

## Plan (separate PRs, in this order)

1. **Power backends**: the tests above, then the SteamOS Manager backend, applying on open / again a few seconds later
   / after resume, and the Steam warning. Validated in gameplay on the Ally X and the Deck. Ships before the new states,
   so no device shows "watts not applied" by default.
2. **States and one primary button**: the state and recommendation functions in the backend, the step header, the
   screens above, the result card and the short-session notice.
3. **Numbers and tabs**: one number per concept, the Power tab folded into Optimize and Measure.
4. **Copy pass**: wording, jargon, translated setting values, the game list on `no_game`.

Before any code, each PR's screens are drawn as mockups and checked by a reviewer with no context. After the code,
each PR is tested in real gameplay on both devices and checked again by a reviewer with no context.

## Changes from v1

From the blind review of v1:

- **Fixed the measuring order.** v1 measured with the old graphics and applied the profile afterwards, so the result
  didn't describe what would run. Now the profile is applied first ("Apply and play") and the play checks it.
- **Added `applied`** (applied, not yet checked) and removed `ready`. Added a precedence order so states don't overlap.
  Defined the step header for each state.
- **Attention reasons:** crashes count at any length; "FPS dropped after an update" now ranks above "target missed",
  which made it unreachable; said how each is detected and what each fix button does.
- **Games whose graphics can't be edited:** separated "unknown yet" from "not editable"; buttons and ticks no longer
  promise graphics.
- **Principle "nothing changes without asking"** now names every action that applies something.
- **Watts are per device**, with Deck examples inside 3–15 W; the "watts not applied" text is per backend.
- **Plan reordered:** power backends first, with the missing tests as prerequisites.
- **Wording:** a glossary; one word ("profile") instead of goal/preset/recommendation; Power removed from the numbers
  table; internal names and file names removed.
