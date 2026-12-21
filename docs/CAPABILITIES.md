# SweetSpot design v15: capabilities, configuration and performance (plan block U1)

Status: **proposal, revision 2** (Dec 21, 2026), for the owner's review before any code. Screens: the design canvas,
page "v15 · capacidades (U1, rev. 2)", and the same screens as images in [design/u1/](design/u1/) for reviewers
without access to the canvas. Plan: [PLAN_OPTIMIZACION.es.md, U1](PLAN_OPTIMIZACION.es.md). Evidence:
[the clean-install audit](AUDITORIA_INSTALACION_LIMPIA.es.md).

## Why

The first user is a new player with no bundled profiles, no history, no Claude, no Panel de Control, and a game that
SweetSpot has never seen. Today the panel collapses everything into one question, "is anything left to do?", and its
answer is wrong in both directions:

- **"Optimized" without doing anything.** The state is "optimized" whenever the panel's to-do list is empty
  (`optimizedNow`, src/index.tsx). A non-Steam shortcut with no settings file on a device without a power backend has
  an empty list, so it shows "Optimized" in the panel, the game list, the library label and the launch notice. The
  same happens when power can't be written (`tdpOk` is true without a backend), with graphics by hand, and for games
  whose graphics can't be checked.
- **Actions that can't run, and success after a failure.** Graphics rows are offered when the file doesn't exist;
  Optimize then fails to write them and still says "Optimized for Balanced".
- **Measuring needs everything at once.** A session is recorded only with FPS samples *and* APU watts, so a device
  that reports FPS but not watts measures nothing, and the panel never says why.
- **Nothing proves performance.** "Optimized" never looked at whether the game reaches its goal.

## Three dimensions, kept apart

| Dimension | Question | Comes from |
|---|---|---|
| **Capabilities** | What can SweetSpot do for this game on this device? | the game's files, how it was added to Steam, the device's power backend and sensors, other plugins |
| **Configuration** | What was applied, and did it work? | SweetSpot's own writes and read-backs |
| **Performance** | What did playing show? | measured sessions at the current goal and configuration |

None is a requirement of another. A game whose graphics are by hand can be optimized through power and FPS alone
(screen 4). A game with every graphics setting applied that gets 48 of 60 FPS is not optimized (screen 5).

### 1. Capabilities

Each capability is evaluated on its own; one missing never hides or blocks the others (CLAUDE.md, rule 1).

| Capability | Can change | Notes |
|---|---|---|
| **Graphics** | the game's settings file, when found, not a template, and SweetSpot knows how to write it | read only when the scales are unknown (Learn) |
| **Power limit** | through Steam's per-game setting, SweetSpot's helper, or not at all | `external` when Panel de Control or the player owns it |
| **FPS limit** | Steam's per-game limit (Steam games only) | |
| **FPS** | — | measured |
| **Stability and frame times** | — | measured; needs frame times, not only an average |
| **APU power** | — | measured (watts) |
| **Battery drain** | — | measured, only while unplugged; never mixed with APU watts |
| **Temperature** | — | measured |
| **GPU use** | — | measured |
| **Compatibility** | — | ProtonDB and crash history |
| **Research** | — | optional, off by default (U3); never needed by the others |

The six measurements are independent: "measuring is available" means at least one of them is, and the panel shows
only the metrics that are valid for this game and device. Which metric counts for which decision is U2 and block 01.

One stable shape per capability. **`null` means "not checked yet"**, never "no":

```
{"status": "ready" | "pending" | "read_only" | "external" | "unavailable" | "unknown" | "failed",
 "exists": bool | null, "readable": bool | null, "writable": bool | null, "verifiable": bool | null,
 "reason": "<stable code>" | null, "source": "<where it comes from>" | null,
 "next": "<stable code of the next action>" | null}
```

- **ready**: SweetSpot can use it now. **pending**: after something the player does (open the game once, close it).
  **read_only**: read, not changed. **external**: someone else owns it; shown, never counted for or against.
  **unavailable**: not on this device or this kind of game, with the reason. **unknown**: not checked yet (fields
  null); never treated as unavailable. **failed**: the last attempt failed, with the reason.
- **reason** codes, first set: graphics `no_file_yet`, `file_missing`, `binary`, `not_found`, `cloud`, `template`,
  `ambiguous`, `unknown_scale`, `profile_unchecked`, `write_failed`; power `no_backend`, `shortcut`, `panel_owns`,
  `player_owns`; FPS limit `shortcut`; each measurement `no_sensor`, `plugged_in` (battery), `no_session_yet`.
- **next**: `open_once`, `change_in_game_and_close` (Learn), `recheck`, `play`.
- **Optional extras are never a device problem.** A missing Panel de Control or Claude Code is not a reason code and is
  never shown as something wrong with the console; `install_backend` is not offered.

### 2. Configuration

Per component SweetSpot can change (graphics, power limit, FPS limit):

```
{"recommended": <value> | null, "basis": "estimated" | "verified" | null,
 "current": <value> | null, "applied": bool | null, "matches": bool | null,
 "already_matched": bool, "pending_at_close": bool, "failed": "<reason>" | null}
```

- `basis` says where the recommendation comes from. **Optimal** stays the word for the recommended values; the panel
  labels them *estimated* until sessions at this configuration confirm them, then *verified*.
- `already_matched`: the player's settings were already the recommended ones before SweetSpot changed anything
  (screen 8). Nothing was written; it's still "configured".
- `failed` is from the last operation and stays until it is retried or solved.

### 3. Performance

```
{"goal": {"priority": ..., "fps": ..., "fps_source": "auto" | "player"},
 "sessions": int, "metrics": {"fps": ..., "stability": ..., "apu_w": ..., "battery_pct_h": ..., "temp_c": ..., "gpu_pct": ...},
 "verdict": "meets" | "misses" | null, "evidence": "<stable code>" | null}
```

- Only sessions at the **current goal and configuration** count; changing either makes earlier evidence history, not
  proof.
- **`verdict` is decided by block 01**, not in U1. U1 only prepares the field: while there's no rule for "enough
  evidence", `verdict` is `null`, `evidence` says what's missing (`no_session_yet`, `not_enough_sessions`,
  `no_fps_metric`), and the states stay honest: "Applied · not checked". One five-minute session never makes a game
  optimized.
- Consequence to accept: until block 01 lands, no game shows "Optimized" or "Goal not reached" in a release; the
  screens with them show where U1 leaves room for that evidence.

## The game's state

The state combines the three dimensions. **When several apply, the first row that holds wins**; the others still show
as lines under the state (what was applied, what's pending, what failed, the performance).

| # | State | Holds when |
|---|---|---|
| 1 | **Analizando** (analysing) | no capability is checked yet (all `null`) |
| 2 | **Sin funciones disponibles** (no functions available) | checked: nothing can be changed, and measuring is known to be impossible on this device |
| 3 | **Aplicación incompleta** (incomplete application) | the last operation left a component unapplied; cleared by a successful retry, or when that component stops being changeable |
| 4 | **Mejora disponible** (improvement available) | what was learned changed the recommendation |
| 5 | **No optimizado** (not optimized) | a component SweetSpot can change differs from the recommendation. A value the player set on purpose, or another plugin owns, is `external` and never counts here |
| 6 | **Objetivo no alcanzado** (goal not reached) | `verdict` = misses (block 01), from sessions at the current goal, context and configuration |
| 7 | **Solo medición** (measure only) | nothing SweetSpot can change; measuring is ready **or not known yet** |
| 8 | **Aplicado · sin comprobar** / **Ya configurado · sin comprobar** | every changeable component matches; `verdict` null |
| 9 | **Optimizado** (optimized) | every changeable component matches and `verdict` = meets |

Why this order: while nothing is known, say so; a failure needs attention first; anything left to apply comes before
judging performance, so a game measured before SweetSpot applied anything is "not optimized" (with the measurement as a
line), never "goal not reached"; a measured miss outranks "pending"; "optimized" is the last word, only when nothing
contradicts it. Evidence belongs to one goal, context and configuration: changing any of them sends the game back to
"pending" until new sessions say otherwise. A check that fails outside an operation (Steam not answering) makes that
capability `failed` for the line under the state and `null` for the state itself. "Partly optimized" is gone: the line under the state names exactly what was applied
("Applied: graphics (13), power limit and FPS limit"; "Applied: FPS limit. Power is managed by Panel de Control").

Rules:

1. **Optimized needs evidence**, not graphics: configuration applied (or already matching) and a `meets` verdict.
2. **External isn't ours.** A limit owned by Panel de Control or the player never counts as applied by SweetSpot.
3. **Only executable actions.** A row is offered only when its capability is ready (or pending at close for a running
   game); the button names what it will do ("Apply power and FPS") and is absent when nothing can be applied.
4. **The result says what happened**: applied, waiting for the game to close, failed and why. Never success after a
   failure.
5. **The goal can always be set**, also in "Measure only": it's what measuring compares against.

## Architecture

- **One decision place: the backend.** A pure module `py_modules/advisor/capabilities.py` (inputs in, dicts out; no
  disk, no network) computes capabilities, configuration, performance and the state. `get_game`, `game_status`,
  `list_games` and the launch notice all return its result, so the panel, the list, the library label and the notice
  can't disagree.
- **The frontend observes, it doesn't decide.** Some facts only the frontend can see: Steam's per-game profile (power
  and FPS limit, whether the player set them), whether the game is a shortcut, Panel de Control's state, which game is
  running. The frontend sends these as **observations** (`{"steam_profile": ..., "panel": {"present": true, "owns_power":
  true} | null, ...}`), unknown ones as `null`; the backend decides. The TypeScript side only renders the stable
  codes and texts; no business rule is duplicated. `set_panel_state` stops trusting a state computed by the frontend.
- **Decky's contract during the change.** `get_game` keeps every field it returns today; the new `caps`, `config`,
  `perf` and `state` fields are added next to them, and old fields go only after the panel stops reading them.
- **Unknown is a value.** Every input may be `null`; the module never guesses "no" from "not checked".

## What the player sees

**"What I can do with this game"**, always reachable under the game's name:

- **Folded to one line** when every relevant capability works ("I can change graphics, power and FPS, and measure your
  sessions"), so the space goes to the goal, the performance and the main action.
- **Open** when a relevant capability is missing, failed or can be unlocked by the player: what works stays as one
  line, each missing one gets its own line with the reason and the next step.
- Not repeated on the screen that already explains a result (13).
- Reasons name the device when it decides ("On Steam Deck I can only set it through Steam's per-game setting"); another
  plugin is introduced as such ("Panel de Control, another Decky plugin you have"); missing optional extras are never
  shown as a problem.

**Performance** card: the valid metrics for this game, the number of sessions, and one sentence; "—" before any
session. **Optimal** column with a tag: *estimated* or *verified*.

## Screens (canvas page "v15 · capacidades (U1, rev. 2)"; images in design/u1/)

1. **New game, before its first launch**: graphics pending (`open_once`); "Apply power and FPS"; measuring unknown.
2. **Applied · not checked**: everything applied, no sessions yet.
3. **Optimized**: applied and verified by four sessions (verdict from block 01).
4. **Graphics by hand, goal met through power and FPS**: graphics read only, optimized anyway.
5. **Everything applied, goal not reached**: 48 of 60 FPS at full power; executable choices, nothing changed alone.
6. **Measures FPS but not watts**: power and APU watts unavailable; FPS, stability and battery shown.
7. **Capabilities still unknown**: being checked; the goal can be set meanwhile.
8. **Already matches before any change**: "Already configured · not checked"; nothing written.
9. **Non-Steam shortcut**: graphics and power applied, no FPS limit, with the reason.
10. **Graphics to learn, power owned by another plugin**: numbered Learn steps; Panel de Control introduced.
11. **Measure only**: goal picker kept; advice leads with what the player can do.
12. **No functions available**: reasons and "Check again".
13. **Incomplete application**: power and FPS applied, graphics failed (file missing).
14. **Game list and library label** with every state.
15. **Reference** (not a player screen): capability states and the precedence table.

## Reviews

- Blind review, round 1 (no context, the screens' text only), applied: a partly optimized game's library label claimed
  a power limit another plugin owns; "4 changes" read as already made; "Optimized" looked the same before and after
  checking; the capability card was too long; the read-only screen had raw values and unclear steps; the
  measure-only advice led with what the player can't do.
- Blind review, round 3 (the 15 images only), applied: a game measured before any change came out as "goal not
  reached"; "nothing changeable, measuring not known yet" fell through to "pending"; "Por comprobar" clashed with
  "pendiente de comprobar" (now "Analizando" and "sin comprobar"); "no functions" blamed the device for measuring
  before any session showed it; the Learn action sat below the fold; a missing graphics file was "no" on one screen and
  "pending" on another (a file not created yet is always pending); the incomplete application was red for a benign
  cause (now amber, with "look for the file again"); the battery unit differed between screens; "improvement
  available" had no example in the list.
- Owner and Codex, round 2, applied here: the three dimensions; Optimized only with performance evidence and without
  requiring graphics; new states (goal not reached, incomplete application, no functions available, applied · pending
  check); independent measurements; one decision place in the backend with frontend observations and `null`; the
  precedence table; the five extra screens; images in the repository.

## Tests (plan U1 output)

The module is tested from tables of fictional cases, profiles off, empty history, no optional services: per
capability absent, `null`, read only, pending, external, failed; non-Steam game, game without a file, unchecked
adapter, quick title change. Required: a binary game with an FPS reader is "Measure only"; a device with FPS but no
watts still measures FPS; a shortcut with an editable file applies graphics without an FPS limit; a game with no
capabilities is never optimized; full configuration with `verdict` null is "Applied · not checked", with `misses`
"Goal not reached", with `meets` "Optimized"; graphics by hand plus `meets` is "Optimized"; every pair of states in
the precedence table resolves to the higher one. The known defects `can_apply_means_the_file_exists` and
`power_context_without_graphics` (part) become required.

## Out of U1

Storing and learning each metric on its own and energy evidence without editable graphics: U2. Research: U3. Native
games without Proton: U4. The rule for enough evidence (`verdict`) and what counts as reaching the goal: block 01.
U1 changes what is shown, offered and decided about state, not how values are chosen.
