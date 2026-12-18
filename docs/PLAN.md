# SweetSpot plan (Dec 2026)

Goal: stop applying generic recommendations and **measure on the Ally X itself** what works best in each game.
Fixed rule: everything is per game, never global, and nothing is applied automatically at launch unless the user asks for it.

## Phase 1 — Battery life in hours  ✓ done (Dec 14)
- Read the real battery (current capacity, not the factory one) from /sys/class/power_supply/BAT0.
- Measure real battery draw while playing unplugged, per game and profile.
- Estimate the draw of profiles not yet measured: system baseline (screen, RAM…) + the profile's TDP
  (or what the game actually draws, according to Panel's telemetry).
- Show "≈ 4 h 20 min" on each profile and a table in Power; mark it "measured" or "estimated".

## Phase 2 — Profile lab  ✓ done · tested while driving in Forza (Dec 14)
- Fixed after the real test: 15 s countdown (games pause when the Steam menu opens), only one search at a time,
  sessions exclude the first 4 minutes (title screen/menus) and use median FPS.
- Pending: repeat the Balanced/Battery comparison in Forza with the fixes.
- ✓ Real FPS: Panel's gamescope reader (get_kiosk_live). MangoHud is not needed.
- ✓ "Find the minimum TDP" (tested in Fields of Mistria: 60 FPS down to 8 W).
- ✓ Per-session log (≥5 min): Panel FPS every 30 s + APU watts (amdgpu PPT); "Your sessions" table with FPS/W and a recommendation; battery life uses those watts.
- Pending (optional): highlight the data-recommended profile in the profile grid.
- FPS source: MangoHud logging to file (launch option, merged without overwriting others) or Panel's HUD.
- "Test profiles": in-game, apply each profile for N minutes and measure average FPS, 1% lows, watts and temperature.
  (Graphics settings only change when the game restarts → test across sessions; TDP can be changed live.)
- Search for the minimum TDP that holds the FPS target (changing TDP live via Panel).
- Data-driven recommendation: FPS per watt, battery hours and stability.

## Phase 2b — Review the panel design  ✓ tabs Profile · Power · Measure · Game (Dec 14); ✓ tested with controller navigation (D-pad/A): Measure could not be scrolled down → table and history made focusable
- Too much information in a single column: split it into tabs or sections (e.g. Profile · Power · Lab · Compatibility).
- The important stuff on top (profile + Optimize); details collapsed or in their own tab.
- Review on the design canvas first, then on the console.

## Real Forza test (Dec 14, driving, plugged in, same starting point)
- Balanced at 25 W: 59.9 FPS (min. 58.1), 26.6 W APU, 79 °C (max. 85) → meets 60.
- Battery at 13 W: 35.1 FPS (min. 27.1), 12.9 W, 68 °C (max. 73) → does not reach 40. To decide: cap at 30 FPS or raise TDP.
- User's decision: 60 FPS in Battery too. Lab while driving with Battery graphics: 60 FPS down to 17 W
  (15 W → 50). Verification session at 17 W: 59.9 FPS (min. 53.3). Profile: Battery = target 60, 17 W.
- Panel turns off its FPS reader 10 s after the last query → the session meter now wakes it up 1.5 s before measuring.

## Profile tab in 3 steps (Dec 14, based on user feedback) ✓
- "What do you want?": FPS (30/40/45/60/90) and, optionally, battery hours (2/3/4 h) → last.json goal.
- "Can it be done?": a single answer based on what was measured (lab steps = FPS at each TDP; sessions ≥5 min):
  Yes → "Apply <profile> at X W" (+ lower-power/better-image alternative, + try better image without measuring);
  No → measured ceiling + "Stay at N FPS"; Don't know yet → measure the applied one or try another.
  Plugged in: best image that makes it; on battery or with hours: whatever draws least. Apply also sets the profile's target.
- "Or pick manually": the 4 profiles. Removed the standalone situation suggestion and the separate Proposal.
- Also: the lab TDP feeds into Optimize; readable levels (no "Level N"); Research in all games.
- Features 1 and 2 covered here. Remaining: 3 (in-game warnings) and 5 (Steam FPS/Hz limit).

## Feature 5 — FPS limit (Dec 14) ✓ tested in-game
- First attempt with Steam's performance profile (SystemPerfStore.UpdateSettings): it is saved, but on the Ally X
  it does NOT take effect (msgLimits.disable_refresh_rate_management = true: Steam does not manage this screen; Panel does not offer it either).
  Mistria stayed at 120 FPS. Reverted in Forza, Ep I Racer and Mistria.
- Now: `gamescopectl debug_set_fps_limit N` (backend, as deck, with XDG_RUNTIME_DIR). Any value (40, 45…):
  Mistria 120 → locked at 45/40/30. last.json fps_cap; set when the game opens and removed when it closes (flag fps_cap_on;
  also removed when the plugin loads if it was left on). If the game is already open, immediately.
- On Apply/Optimize the limit = FPS target; "Restore backup" removes it. Screen refresh rate: we don't touch it.
- Dec 16: replaced. Steam set its own limit over gamescope's a few seconds into the game. The limit now goes into
  Steam's per-game profile as the client setting gamescope_app_target_framerate (not the old perf fields above),
  which does work on the Ally X (40 FPS measured). See USER_JOURNEY.md, "Watts".

## Feature 3 — In-game warnings (Dec 14) ✓ (unit tests)
- live_check(appid, fps) from the 30 s sampling; _live_warnings: FPS < 90% of target averaged over 3 min; Tctl ≥ 94 °C for ~2 min;
  with an hours target, if it won't be reached; battery ≤ 20%. Once per session; nothing in the first 3 minutes or during the lab.
- Toast; tapping it opens SweetSpot (Profile, or Power if it's temperature). Still needs to be seen in a real session.
- Dec 18 (seen in a real session, Galactic Racer on the Ally): tapping the FPS toast did nothing and the panel showed
  nothing. Now the text says where to look, opening from Notifications waits for Decky to close the menu, and the panel
  shows a card with the proposal while the game is open (USER_JOURNEY.md, owner decision 13). Hours warning removed.

## Phase 3 — Detect crashes and fix them  ✓ done (Dec 14)
- ✓ Signals: crash reporter processes (CrashReportClient, winedbg, WerFault…), Unity/Unreal logs written during the session,
  and two exits in a row within 60 s. (Steam does not keep the game's output and the exit code is almost always 0.)
- ✓ Warning on exit + "Stability" card in the Game tab: try another Proton version (without repeating the ones that failed).
- ✓ Remembers the version that lasted 10 min straight.
- ✓ If GE-Proton is missing, suggests installing it with Wine Cellar (already installed). Installing directly: pending (its API is not public).
- Very short session or error in the Proton log → warning with probable cause.
- Propose another Proton version or launch option; test and remember the one that works.
- Install GE-Proton with one tap if it is the recommended one and missing.

## Phase 4 — A profile for any game  ✓ AI done (Dec 14)
- ✓ "Research this game" (Profile tab, if there is a settings file and no bundled profile): the user's Claude Code
  in safe mode, only WebSearch/WebFetch, JSON output with a schema. Sends only name, engine and graphics keys (no paths).
  Keys and types are validated; saved to settings/profiles/<appid>.json (.bak backup if it already existed). Tested with Moonlighter 2:
  59 s, 4 profiles, low confidence → only FPS and resolution automatic, the rest "do it yourself in the game".
- Pending: Source, RE Engine, Frostbite, Godot adapters. No installed game uses those engines to test them.

## Phase 5 — Profiles by situation  ✓ done (Dec 14)
- Different profile for battery, plugged in and TV. Only as a suggestion ("You're plugged in: switch to Quality?").
- ✓ Situation: TV (external DRM connector connected) > plugged in (Mains source online) > battery.
- ✓ Learns: what you apply in each situation is kept as a preference (applied/<appid>.last.json → situ). "Keep it like this" too.
- ✓ With no preference, it only suggests if the current profile was chosen in another situation (battery→Balanced, plugged in/TV→Quality).
- Pending: test TV for real with a dock/cable; profiles applied before today have no situation and suggest nothing.

## Phase 6 — Per-game history  ✓ done (Dec 14)
- Per-session timeline: profile, watts, FPS, temperature, battery used; warning if an update makes things worse.
- ✓ Each session (≥5 min) also stores: average/max temperature (k10temp, after warm-up), % of battery used
  (only if it started and ended unplugged), Steam buildid, Proton version and situation.
- ✓ Measure tab → "History": last 8 sessions and unexpected exits; marks "after update".
- ✓ Warning if, with the same profile, the new version gives <90% of the previous one's FPS (≥10 min on each).
- Pending: see it with real sessions (sessions.json has been empty since the menu measurements were cleaned up).

## Phase 7 — Share and publish  ⏸ postponed (Dec 14): no git yet
- Decision: the published version does NOT include "Research" (it would use each console's Claude account). Option A: profiles
  researched and tested here are included as fixed profiles in profiles/. Already prepared: the feature is only enabled
  if settings/sweetspot/ia_local exists (created by hand on this console).
- Later, optional: each person's own API key.
- Export/import profiles; shared repository of profiles verified on the Ally X.
- Support for other devices (Ally, Legion Go, Steam Deck) and publishing on the Decky store. Requires git.

## Coexistence with Panel de Control (Dec 14)
Panel complements, it is not a requirement.

| What | Who does it | Without Panel |
|---|---|---|
| FPS | SweetSpot: `py_modules/advisor/fpsprobe.py` (gamescope_control protocol, separate process). Panel only as a fallback if gamescope does not respond | Works |
| Graphics, Proton, launch options, FPS limit (gamescope) | SweetSpot | Works |
| Measured sessions, battery life, warnings | SweetSpot | Works (no real watts: uses the profile's) |
| Change TDP, minimum TDP lab | Panel (root, it owns power management) | Own TDP (ROG Ally): per game, applied on open and restored on close; lab included. No Auto-TDP |

Rules to avoid clashing with Panel:
- TDP is written only through Panel's API, always with `context_appid` and scope "game".
- A TDP the user set by hand in Panel is not overwritten (keepMine rule).
- If Panel has Auto-TDP for the game, the FPS limit does not go below its FPS target (otherwise Panel would raise watts).
- Testing: `localStorage["sweetspot:sin-panel"]="1"` simulates Panel being absent.

### Own TDP without Panel (Dec 14)
- `plugin.json` has the `root` flag, but when `main.py` is imported (`_drop_root`) the plugin launches
  `py_modules/advisor/tdp_helper.py` (the only code running as root: it only writes asus-armoury's `ppt_pl1_spl/pl2_sppt/pl3_fppt`,
  integer and within min/max, all three set to the same value like Panel), gives its folders back to `deck` and
  drops to `deck` for everything else (game files, Steam, Claude, gamescope). Helper over stdin/stdout; dies when the pipe closes.
- Never writes if Panel is installed and not disabled (`loader.json` → `disabled_plugins`).
- `native_tdp.json` {appid: W}. Applied when the game opens; when it closes (or the plugin unloads) the previous TDP is restored.
- Frontend: `pdcTdp()` returns the same object with `native: true`; the UI does not change except for texts and no Auto-TDP.
- Tested in Forza with Panel disabled: 25/20/15/10 W → APU draw 25.0/20.0/15.0/10.0 W; full lab
  from the UI (Balanced: 17 W for 60 FPS, same as with Panel); on close it went back to 13/15/15.
- Decky gotcha: after disabling/enabling a plugin, the Decky menu kept rendering the old version of SweetSpot
  (even after reinstalling). Fixed by reloading the Steam UI. Added fallback: the panel checks every 1.5 s whether the game changed.
