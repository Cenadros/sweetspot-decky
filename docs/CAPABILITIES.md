# SweetSpot design v15: capabilities, configuration and performance (plan block U1)

Status: **approved with adjustments, revision 2b** (Dec 21, 2026). Screens: the design canvas,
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

`perf` also carries `seen`, what the verdict (or the lack of one) goes by, only to be told with it: the FPS its last two sessions were judged by (`fps`, the
median, oldest first; of one the history no longer has, that of all its readings), their minutes (`min`), how many there are (`n`), when the last one was (`at`), and whether they're known to be played as the game is
set up now (`as_now`). `null`: there's none.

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
| **Research** | — | optional, experimental, off by default; only with the player's consent and a provider installed (U3, `advisor/aiprovider.py`); never needed by the others |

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
- **`verdict` is decided by block 01** (`performance.goal`, docs/EVIDENCE.md, "The performance verdict"): the last two
  sessions played as the game is set up now agree that it holds its target smoothly (`meets`) or that it doesn't reach
  it (`misses`). Otherwise it's `null`, `evidence` says what's missing (`no_session_yet`, `not_enough_sessions`,
  `unstable`, `stability_unknown`, `power_unknown`, `graphics_unknown`), and the state stays "Applied · not checked". One session never makes a game
  optimized.
- Accepted by the owner: until block 01 landed, no game showed "Optimized" or "Goal not reached"; the screens with them
  show where U1 left room for that evidence. **During U1 no text promises an automatic check** that doesn't exist
  yet ("I'll say it's optimized when…"): the performance card only says what was measured, or "no sessions measured
  with this configuration yet".
- **Measured and estimated stay apart.** APU power (W) and battery drain (%/h) are measured, separately and never
  mixed; battery life in hours is an extrapolation and is always labelled *estimated*.

## Applying (block 02)

Optimize runs part by part (`src/optimize.ts`), each with its own result:

| Result | Means |
|---|---|
| `applied` | written, and read back with the value asked: graphics by the backend's transaction, the FPS limit by Steam's answer to that very request, the power limit by who holds it (Power Control's profile of the game, Steam's answer, SweetSpot's helper) |
| `pending` | accepted, not written yet: `open` (the game's launch), `close` (its close), `confirm` (sent, and nobody has said it's there after 8 s). Closed since the panel looked, by what Steam says as its turn comes (once the priority is kept), nothing waits for a close that's over: the graphics are written, once the backend sees it closed. Opened since, or again before that, they wait for its close. If Steam doesn't say, it goes by the panel's look Closed while they were being queued, with nobody in the backend left to see that close (`queue_graphics` says "closed"), they're asked to be written in the queue's place, still only once it's seen closed |
| `unchanged` · `unsupported` | nothing to change; it can't be changed here |
| `failed` | refused, an error, another value in force after 8 s, or out of date, with why |

- **Sent isn't applied.** A power limit taken without an error is `pending` until it's read back; so is an Auto-TDP until
  its target is.
- **One part failing never hides the rest**, and nothing else is touched to make up for it. An exception in one is that
  part's failure. Pressing again tries only what's left: the backend offers only what still differs.
- **An order belongs to a game, a priority, an FPS target and a proposal.** The panel sends back the fingerprint of the
  graphics it showed (`proposals`); if they'd be others now, nothing is written, limits included, and it says so.
- **What waits is checked again when it's written**, also after the plugin starts again:
  - *Graphics for the close*: only if the priority, the FPS target and the values are still
    the same (what an Unreal goal takes from
    the game's own window and resolution doesn't count: the game may rewrite it as it closes). Once they aren't, they no
    longer count as waiting and today's are offered. It's looked at before waiting for the game to be fully closed, after,
    and once its copy is made, with the player's choices held still until the files are written; writing with the game closed does the same. Each request has its own identity
    (`gfx_req`): one that ends never removes another queued since, not even for the same priority.
  - *Limits for the launch* (Steam's, the helper's or Power Control's): only if the priority and FPS target are still
    theirs, or if the value is the one recommended now anyway. The panel keeps what it was handed until the game is on
    screen, so it asks (`steam_perf_check`) right before writing in Steam's profile.
  - Going back before then, they stand. Otherwise the game keeps what it had; if a Restore was waiting when they were
    accepted, that Restore. A removal never goes out of date. Orders from before this block carry no note, and are
    written as before.
- **What waited for Power Control ends when it's read holding it**, not when it took the order. Unconfirmed or not taken, it
  stays for the next launch and it says so, once; with the game open the power limit is offered again (`tried`). It's removed only if it's still that very request (`tdp_pending_done`, compared
  whole). Without Power Control it stays too: it's never written as SweetSpot's own limit instead.
- **A limit written at once retires the one that waited before it's sent**, on the disk (flushed, its folder too), so
  no restart or power cut brings it back. Only the one seen at the press is retired: if that look fails, one found later may
  be newer, so nothing is removed. If it can't be known what waited, or that it's gone for good, the new one isn't sent and
  it says "not applied". One accepted after the
  button was pressed is a later one: it's kept. Refused afterwards, the old one doesn't come back.
- **With Power Control there, the power is its**: a limit of SweetSpot's own that waited for Steam's profile from before isn't
  handed over (the FPS limit is).
- **A list that can't be read isn't an empty one**: nothing is written over it, so no other game loses its order. One an
  earlier version left cut halfway is set aside whole (`pdc_pending.json.damaged-…`) at the next start.
- **Nor are the graphics values the player set or captured** (`overrides/` and `captures/<appid>.json`): while they can't be read, or if they're damaged, Optimize
  writes no graphics in their place, and what's queued waits. Setting or clearing one with the file unread fails and leaves it as it was;
  a damaged one is copied whole first (`….json.damaged-…`). It's saved in one go. It's the
  very look a proposal is put together from that says whether they could be read (`_own_unread`), each time it's worked out: as it's pressed, as it's queued and right before it's written. The editor
  shows no rows from one like that: it says that it couldn't read them, and can be asked again. A session closed without being able to read them, in any of the looks it's learned by, is kept with what it
  measured, and it neither votes, nor confirms or takes back what's on offer. Nor does the panel note a graphics step as in place then: it's
  looked at again the next time it asks. Watts alone don't wait for them (`tests/test_own_values.py`).
- **Power Control's steps stop at the first refusal**: `false`, `{ok: false}`, no answer, or an answer whose own state says
  otherwise. Before each one, Panel must still have that game as its active one, and whoever asked still have their turn.
- **Power writes go one at a time, and a turn that's over is over**: after 15 s it can't send anything, whatever it was
  waiting for answers later. If something was already sent and not answered, nobody can say it was cancelled: it's "not
  confirmed yet", and the next write waits for that answer, never alongside. Nobody waits for ever: a write that can't
  get its turn in 15 s isn't sent, and says "not applied". If the answer never comes (the other plugin was reloaded
  halfway), that lasts until SweetSpot's panel is loaded again.
- **Each order says what it's for**, and is refused if the player has moved on by the time it arrives: confirming one part
  can take seconds.
- A limit the console doesn't take whole (25 of 30 W, unplugged) isn't waiting: it's in force as written, and not applied
  as asked.
- One operation at a time for each game, whatever is pressed. While a new FPS target is being saved, Optimize waits:
  what's on screen isn't for it yet.
- `state.install` says how much is in place (`unsupported`, `recommended`, `partial`, `pending`, `applied`) and
  `perf.proof` whether it's been proven (`unmeasured`, `measuring`, `verified`, `below`, `unstable`, `unknown`). They're
  apart: something applied may not be proven, and an improvement may be on offer for what's verified. No screen shows
  them yet as such (docs/design/b02).

## The game's state

The state combines the three dimensions. **When several apply, the first row that holds wins**; the others still show
as lines under the state (what was applied, what's pending, what failed, the performance).

| # | State | Holds when |
|---|---|---|
| 1 | **Aplicación incompleta** (incomplete application) | an operation left a component unapplied. It stays while the error needs attention, **even if that capability later disappears**; it clears only when that component is applied successfully, or with Restore |
| 2 | **Analizando** (analysing) | nothing can be changed now and part of what SweetSpot could do isn't checked yet (`null`) |
| 3 | **Sin funciones disponibles** (no functions available) | checked: nothing can be changed, and measuring is known to be impossible on this device |
| 4 | **Objetivo no alcanzado** (goal not reached) | an **evaluated configuration** (every changeable component matches: applied or already matching) and enough evidence, at the current goal, context and configuration, that it misses (`verdict` = misses, block 01). An available improvement is shown as the fix, a secondary action |
| 5 | **Mejora disponible** (improvement available) | what was learned changed the recommendation |
| 6 | **Sin optimizar** (not optimized yet) | a component SweetSpot can change differs from the recommendation. Neutral colour: a new game isn't a problem. A value the player set on purpose, or another plugin owns, is `external` and never counts here |
| 6b | **Aplicación pendiente** (application pending) | nothing left to apply, but a requested change isn't written yet: graphics at the game's close, a limit at its launch, or as soon as Steam confirms the write. The line under it says what waits and when. A change waiting is never applied, matching or verified |
| 7 | **Solo medición** (measure only) | nothing SweetSpot can change; at least one measurement is **confirmed** on this device |
| 8 | **Pendiente de medir** (measuring to be known) | nothing SweetSpot can change; measuring not known yet (no session on this device). Never shown as confirmed |
| 9 | **Aplicado · sin comprobar** / **Ya configurado** | every changeable component matches; `verdict` null. "Ya configurado" when SweetSpot changed nothing because the player's settings already matched; the line under it says so and that performance is still to check |
| 10 | **Optimizado** (optimized) | every changeable component matches and `verdict` = meets (block 01) |

Why this order: an unapplied component needs attention first, even when every capability went away meanwhile (an
incomplete application is never hidden by "no functions"); while nothing is known, say so; a measured miss of an
evaluated configuration is the main fact, with the improvement as its fix; anything left to apply comes before
reporting what's already right, so a new game, or one measured before SweetSpot applied anything, is "Sin optimizar"
(the measurement as a line), never "goal not reached"; "optimized" is the last word, only when nothing contradicts it.
Evidence belongs to one goal, context and configuration: changing any of them sends the game back to row 9 until new
sessions say otherwise. A check that fails outside an operation (Steam not answering) makes that capability `failed`
for the line under the state and `null` for the state itself. "Partly optimized" is gone: the line under the state
names exactly what was applied ("Applied: graphics (13), power limit and FPS limit"; "Applied: FPS limit. Power is
managed by Panel de Control").

Colours: green only for Optimizado; red for Objetivo no alcanzado; amber for what needs attention (Aplicación
incompleta); blue for applied or improvement; neutral for Sin optimizar, Solo medición, Pendiente de medir, Analizando
and Sin funciones disponibles.

Rules:

1. **Optimized needs evidence**, not graphics: configuration applied (or already matching) and a `meets` verdict.
2. **External isn't ours.** A limit owned by Panel de Control or the player never counts as applied by SweetSpot.
3. **Only executable actions.** A row is offered only when its capability is ready (or pending at close for a running
   game); the button names what it will do ("Apply power and FPS") and is absent when nothing can be applied.
4. **The result says what happened**: applied, waiting for the game to close, failed and why. Never success after a
   failure.
5. **The goal can always be set**, also in "Measure only": it's what measuring compares against. The priorities keep
   their names everywhere: Batería, Equilibrado, Calidad. The FPS target is its own control in the goal card ("FPS
   objetivo · 60 automático ›"), a real focusable button reachable with the gamepad, not only the corner text.
6. **No advice SweetSpot can't stand behind.** "Measure only" never says that lowering graphics will save power
   without an FPS limit; it suggests the game's own FPS limiter as a possibility ("if the game has one…"). When the
   power limit is at the device's maximum, it says exactly that ("you've reached the available power limit"), not
   that more watts wouldn't help.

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

**Learning graphics (screen 10)**, reviewed against today's code (`_learn_plan`, `_learn_run`, `_learn_backup`,
`_learn_restore`, `optimal.scale_from_presets`):

- What "Learn this game" does: it keeps an exact copy of the settings file (bytes, modification time, permissions;
  never overwriting an earlier copy), writes only the game's preset setting (Low, Medium, High in the game's spelling),
  opens and closes the game for each, reads what the game saved, and puts the file back byte for byte. It never
  restores under a running game (the game would save over it); that waits for the game to quit. Cloud-synced files,
  registry settings and numeric presets are refused.
- Scales: a setting's order is learned only from values the game itself wrote for **at least two** presets, only when
  they move in one direction, and steps in between are never assumed. One observation never gives a scale.
- The earlier screen asked the player to change the graphics by hand; that path (`learn_start`/`learn_finish`) only
  finds which file the game uses, it learns no scale. The screen now describes the real process.
- For a later block (not U1): the learning copy is its own mechanism, not filesafe's transaction; a copy left by a
  crash is restored, or dropped when the file changed more than an hour later (the player played since), which
  decides by time, not by content. Moving learning onto filesafe (fingerprints, the shared journal) would make both
  paths recover the same way.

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
- Owner and Codex, approval with adjustments (Dec 21), applied: "Sin optimizar" in a neutral colour; "Ya
  configurado" with the explanation underneath; "Pendiente de medir" apart from "Solo medición"; goal not reached
  above an improvement, which becomes its fix; an incomplete application stays while it needs attention; no promise
  of automatic checks in U1; measured power and drain apart from estimated battery life; the power limit wording;
  the measure-only advice; the visible FPS target control; the learning screen matched to what the code does.
- Codex review of PR #72 (commit 62c0b4c), applied: a change waiting (graphics queued, an FPS limit Steam hadn't
  confirmed, a power limit saved for the launch) counted as applied, so "Aplicación pendiente" was added; the panel
  sent `matches` booleans that outlived a new goal, FPS target or a change on Steam's slider (now values, stamped);
  the list and the library skipped what the panel had found (one evaluation now); Panel de Control without an answer
  came out as ready (now unknown); a mixed session at another FPS target counted as measured at this one; a failure
  while queueing graphics wasn't kept; the fallbacks could still say "Optimized". Each is a required test with real
  sequences through the endpoints (`sequences` in `tests/clean_env.py`).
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

## As implemented (U1)

- `py_modules/advisor/capabilities.py` decides; `main.py` (`_game_eval`) gathers the facts and returns them as `eval`
  from `get_game`, `game_status`, `list_games` and `game_state`, and the launch notice sends its `state` code.
  `src/caps.tsx` only turns the codes into words.
- The panel sends what only it sees through `game_state(appid, obs)`, as **values, never conclusions**: the power
  backend, whether it may write, whether Panel de Control owns it, the watts Panel de Control holds, its Auto-TDP,
  its suggestion and whether the game has its own entry there. The backend compares them, and stamps them with an epoch bumped whenever Panel de Control's limit may have changed (a session with Panel de Control
  closes, a limit saved for the launch is written, Restore, a power limit applied); a stamp that no longer matches
  drops the comparison, and the eval's `obs_epoch` makes the panel send a new observation. "Check again" looks at
  everything anew (`get_game(appid, fresh)`). With SweetSpot's own backends the current limit is read by the backend itself. The recommended
  watts are the backend's since block 04 ([design](design/b04/README.md)). `set_panel_state` is kept for Decky's contract, and with it the
  learning that reads the panel's old state (`_learn_context`) until U2 moves it.
- The FPS limit is decided from values only the backend holds: what was requested (`steam_pending`), what Steam
  confirmed its profile holds (`steam`), and who wrote it (`steam_player`: a value the player set on Steam's slider
  matches, but is never applied by SweetSpot). A request Steam hasn't written is waiting (`open`, or `confirm` with the
  game open); graphics queued with the game open wait for the `close`; a power limit saved for Panel de Control,
  Steam's profile or SweetSpot's helper waits for the launch until it is written (`native_written` for the helper).
- Each request to Steam's profile is numbered (`steam_pending.req`); `src/steamperf.ts` answers with that number, and
  only the answer to the last request issued (`steam_req`, kept after it is confirmed) with the value it still waits
  for confirms it and clears an earlier failure of that part. An older request's answer, or failure, arriving late,
  and a repeated answer, are dropped before anything is changed; the player's own changes and unnumbered answers
  (an older frontend) keep working by value. A refused write (`failed`) marks the part as unapplied and keeps it requested. In the panel, Optimize's FPS
  limit follows `src/fpscap.ts`: `set_fps_cap` only accepts the request; the outcome is confirmed (Steam's profile
  holds this value, written by SweetSpot), at the launch (game closed), waiting for Steam (game open, not confirmed
  within 8 s) or failed (`false` or an exception). Only confirmed and failed are recorded, so a retry still waiting
  never clears an earlier failure. `tests/frontend/fpscap.test.ts` drives that flow with a fake backend.
- The panel, the library label, the game list and the launch notice run the **same** evaluation. The slow looks
  (Ludusavi's locations, the learning plan) are reused for up to two minutes while the profile and the number of
  closes without a file stay the same, so the list doesn't search every game each time and never sees less than the
  panel.
- Sessions counted under the state are whole ones (not mixed) at the game's goal **and** FPS target; the line says so
  ("2 sessions measured at this priority and 40 FPS"), not "with this configuration": the rest of the context is
  block 03's.
- Without the backend's answer (it failed), the panel, the list and the library label fall back to the old reading, but never say "Optimized".
  - The list and the label say at most "Applied · not checked", and the list's counter has the game among the ones not checked.
  - The panel says "Not checked" where it would find nothing left to change: a limit may be missing or waiting, or there may be nothing to apply. If something's left, or
    the graphics are up to the player, it says that. By the answer for what's on screen only, a limit is ticked (the player's
    own, by any answer, as theirs) and the average FPS are put next to the target.
- The label on a game's page and the list are of one game: a shortcut that becomes another one while it's read is read again (as `get_game` is), and
  if it won't stay the same nothing's told of it (in the list it's still there, not checked, and nobody waits for a write under way). The label drops an older answer that comes late and what was said of the game before, and the FPS
  next to "Optimized" are the ones it was judged at.
- An incomplete application lives in its own file (`applied/<appid>.op.json`), outside the game's records, so a
  failed write still leaves those exactly as they were (block 00B). `apply_graphics` sets and clears the graphics
  part; `record_apply` the power and FPS parts the panel applies; a Restore clears it.
- Which metrics this device's sessions gave is kept in `measure_seen.json` after any session of 5 minutes or more,
  whether or not it was recorded; how each metric is stored and learned is U2.
- "Applied" or "Already configured" needs **every** part SweetSpot can change compared and matching; a part not
  compared yet (no observation from the panel) gives "Analizando", and a part with nothing recommended yet (no watts
  known for the goal) doesn't count either way. A limit owned by Panel de Control or the player is never counted as
  applied by SweetSpot.
- The panel's last observation is dropped when it no longer describes the console (Panel de Control turned on or off,
  another power backend); Panel de Control installed but not answering sends no observation (unknown, never "no").
- A power limit saved for the game's next launch is reported as waiting, not as applied; Optimize never reports
  anything when nothing ran.
- `can_apply_graphics` now also requires the goal's files to exist (`can_apply_means_the_file_exists` is a required
  test).
- The FPS target stays the goal card's Automatic FPS switch and FPS slider: both are Decky's own gamepad controls.

## Out of U1

Storing and learning each metric on its own and energy evidence without editable graphics: U2. Also U2: battery
drain is noted as measurable from the battery status at the session's end, so a session started plugged in and
unplugged just before closing counts; it should require discharging over the session. Research: U3. Native
games without Proton: done in U4 (docs/design/u4). The rule for enough evidence (`verdict`) and what counts as reaching the goal: block 01.
U1 changes what is shown, offered and decided about state, not how values are chosen.
