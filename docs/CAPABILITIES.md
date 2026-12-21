# SweetSpot design v15: what SweetSpot can do for each game (plan block U1)

Status: **proposal** (Dec 21, 2026), for the owner's review before any code. Screens: the design canvas, page
"v15 · capacidades". Plan: [PLAN_OPTIMIZACION.es.md, U1](PLAN_OPTIMIZACION.es.md). Evidence:
[the clean-install audit](AUDITORIA_INSTALACION_LIMPIA.es.md).

## Why

The first user is a new player with no bundled profiles, no history, no Claude, no Panel de Control, and a game that
SweetSpot has never seen. What SweetSpot can do for that game depends on things that have nothing to do with each
other: whether its settings file exists and can be read, how the game was added to Steam, which power backend the
device has, and which sensors answer. Today the panel collapses all of that into one question, "is anything left to
do?", and its answer is wrong in both directions:

- **"Optimized" without doing anything.** The state is "optimized" whenever the panel's to-do list is empty
  (`optimizedNow`, src/index.tsx). A game with no settings file, no power control and no FPS limit (a non-Steam
  shortcut on a device without a power backend) has an empty list, so it shows "Optimized", in the panel, the game
  list, the library label and the launch notice. The same happens when power can't be written (`tdpOk` is true when
  there is no backend), when graphics are by hand, and for any game whose graphics can't be checked (the backend
  never corrects that state).
- **Actions that can't run, and success after a failure.** Graphics rows are offered when the profile can't be
  written or the file doesn't exist; "Optimize" then fails to write them and still says "Optimized for Balanced".
- **Missing sensors are invisible.** Without an FPS reader or an APU watts sensor no session is ever recorded, so
  nothing is measured or learned, and the panel never says why.

## The model: capabilities, each on its own

A **capability** is one thing SweetSpot can do for a game. Each is evaluated on its own; one missing never hides or
blocks the others (CLAUDE.md, rule 1).

| Capability | Exists | Readable | Writable | Verifiable |
|---|---|---|---|---|
| **Graphics** | the game's settings file was found and is still there | its values and scales are understood | the file is there, it isn't a template, and SweetSpot knows how to write it (checked profile, the player's capture, or values it understood itself) | the values can be read back after writing |
| **Power limit** | the device has a power backend (Steam's per-game setting, SweetSpot's helper, Panel de Control) | the current limit can be read | SweetSpot may set it for this game (Steam games only through Steam's per-game setting; not when Panel de Control or the player owns it) | the applied limit can be read back |
| **FPS limit** | Steam's per-game FPS limit exists for this game (Steam games, not non-Steam shortcuts) | the current limit can be read | yes when it exists | read back from Steam |
| **Measuring** | an FPS reader and an APU watts sensor answer on this device | a session of 5 minutes or more was recorded | never written | — |
| **Battery** | the battery reports its discharge | while on battery | never written | — |
| **Compatibility** | ProtonDB and crash history | when online / after a crash | never written | — |
| **Research** | optional, off by default (U3); never needed by the others | | | |

Each capability reports, in one stable shape:

```
{"status": "ready" | "pending" | "read_only" | "external" | "unavailable" | "unknown" | "failed",
 "exists": bool, "readable": bool, "writable": bool, "verifiable": bool,
 "reason": "<stable code>", "source": "<where it comes from>", "next": "<stable code of the next action>" | null,
 "applied": bool | null, "matches": bool | null}
```

- **ready**: SweetSpot can change it now. **pending**: it can, after something the player does (open the game once,
  close it). **read_only**: SweetSpot can read it but not change it (graphics with unknown scales). **external**:
  someone else owns it (Panel de Control, the player's own Steam slider): shown, never counted as SweetSpot's.
  **unavailable**: not on this device or this kind of game, with the reason. **unknown**: a reading is missing (no
  session yet); never the same as unavailable. **failed**: the last attempt failed, with the reason.
- **reason** codes are stable so the panel, the list, the library label and the tests say the same thing. First set:
  graphics `no_file_yet`, `file_missing`, `binary`, `not_found`, `cloud`, `template`, `ambiguous`, `unknown_scale`,
  `profile_unchecked`, `write_failed`; power `no_backend`, `shortcut`, `panel_owns`, `player_owns`; FPS limit
  `shortcut`; measuring `no_fps_reader`, `no_power_sensor`, `no_session_yet`.
- **next** says what unlocks more: `open_once`, `change_in_game_and_close` (Learn), `recheck`, `install_backend`
  (never suggested for an optional extra), `play_5_min`.

Where it lives: a new pure module `py_modules/advisor/capabilities.py` (inputs in, dict out; no disk, no network),
called by `get_game`, `game_status`, `list_games` and the launch notice so every place says the same. Panel de Control
is seen only by the frontend: the frontend fills the power capability from it with the same function's rules
(mirrored in `src/capabilities.ts`, both tested against the same table of cases). `get_game` keeps every field it
returns today: the new `caps` field is added next to them, and the old fields are removed only after the panel no
longer reads them (Decky's contract during the change).

## The game's state, from its capabilities

The state is no longer "nothing left to do". It says what SweetSpot did, for what, and how sure it is.

| State | When | Library label / list |
|---|---|---|
| **Optimized** | Graphics are writable and match the optimal values, and every other writable capability matches. Until a session confirms it, the chip says so: "Optimized · not checked" | "Optimized · Balanced 60" / "Optimized · not checked" |
| **Partly optimized** | Something SweetSpot can write was applied and matches, but graphics are not writable (pending, read only, unavailable). The label names only what SweetSpot applied, never what another owns | "Partly optimized · FPS" |
| **Not optimized** | At least one writable capability differs from the optimal value | "Not optimized" |
| **Improvement available** | As today: learning changed the recommendation | "Improvement" |
| **Graphics to learn** | Graphics pending (`open_once`, Learn) and nothing else is writable or nothing else differs | "To learn" |
| **Measure only** | Nothing is writable, but SweetSpot can measure sessions | "Measure only" |
| **Can't help yet** | Nothing writable and nothing measurable | "Can't help yet" |

Rules:

1. **Never "Optimized" by default.** Optimized needs graphics written and matching. A game where SweetSpot wrote
   nothing is never optimized, whatever the to-do list says.
2. **Applied is not verified.** Under the state, one evidence line: "Applied · not checked while playing yet" until a
   session of 5 minutes or more is measured at this goal; then "Checked: 58 of 60 FPS in 2 sessions". Without
   measuring, the line says why ("This device doesn't report FPS: I can't check it").
3. **External isn't ours.** A power limit owned by Panel de Control or by the player is shown as such and doesn't
   count for or against the state.
4. **Only executable actions.** A row is offered only if its capability is ready (or pending at close for a running
   game). The Optimize button names what it will do ("Optimize graphics, power and FPS", "Apply power and FPS"), and
   is absent, not disabled, when nothing can be applied.
5. **The result says what happened.** After Optimize: what was applied, what is waiting for the game to close, and
   what failed and why. Never a success message after a failure.
6. **The goal can always be set.** Priority and FPS target can be chosen even when nothing can be applied: they are
   what measuring compares against.

## What the player sees

**"What I can do here"**, a short card under the game's name. What works is one line ("I can: power limit and FPS
limit"); only what is missing gets a line of its own, with the reason and the next step. When everything works it
folds into one line. It is left out of the screen that already explains a result (8). It replaces the scattered notes
(`energy.noPdc`, `v8.power.unknown`, `game.file.*`) with one place. Reasons name the device when it decides
("On Steam Deck I can only set it through Steam's per-game setting, which shortcuts don't have"), and another plugin
is introduced as such ("Panel de Control, another Decky plugin you have installed").

Blind review (Dec 21, no context, the screens' text only), applied: the library label of a partly optimized game
claimed a power limit another plugin owns; "4 changes" read as already made ("4 changes to apply"); "Optimized"
before and after checking looked the same in the panel; the capability card was too long; the read-only screen had
raw values and unclear steps (now numbered, values folded); the measure-only advice led with what the player can't
do. Kept on purpose: the word "Optimal" (owner's rule: optimal means optimal) and the goal picker in "Measure only"
(plan U1: the goal is what measuring compares against).

Screens (canvas page "v15 · capacidades"):

1. **New game, before its first launch** (Steam, Proton, file not created yet): graphics pending (`open_once`), power
   and FPS ready. "Apply power and FPS" now; the state after it is "Partly optimized".
2. **Graphics found, everything ready**: as today's table, plus the evidence line "Applied · not checked yet".
3. **Optimized and checked**: the evidence line from measured sessions.
4. **Non-Steam shortcut with an editable file**: graphics ready; FPS limit unavailable (`shortcut`); power as the
   device allows. After Optimize: "Optimized · graphics and power", with "no FPS limit on shortcuts" said once.
5. **Graphics read only** (unknown scale) **and power owned by Panel de Control**: the rows are shown for reference,
   power "managed by Panel de Control"; Learn as the next step.
6. **Measure only**: no graphics, no power backend, no FPS limit; sensors work. Priority and FPS target still set;
   the last session against the target; no Optimize button.
7. **Can't help yet**: nothing writable, no sensors. Why, what was checked, "Check again".
8. **Optimize with a partial result**: power and FPS applied, graphics failed (file missing): what happened and what
   to do.
9. **Game list and library label** with the new states.
10. **Row states**: ready, pending at close, read only, external, unavailable, unknown, failed.

## Tests (plan U1 output)

Backend to panel state, with profiles off, empty history and no optional services, per capability: absent, read
only, write pending, failure; panel closed, non-Steam game, game without a file, unchecked adapter, quick title
change. Required cases: a binary game with sensors can measure ("Measure only"); a shortcut with an editable file
applies graphics without an FPS limit ("Optimized · graphics and power" or "Partly"); a game with no capabilities is
never "Optimized". The known defects `can_apply_means_the_file_exists` and `power_context_without_graphics` (part)
become required.

## Out of U1

Getting energy evidence without editable graphics is U2; research is U3; native games without Proton are U4; the
learning rules (what counts as reaching the target) are block 01. U1 changes what is shown and what is offered, not how
values are chosen.
