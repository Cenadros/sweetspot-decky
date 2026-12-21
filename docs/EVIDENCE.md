# What a session is evidence for (plan block U2)

Status: backend implemented (branch `u2-energy-evidence`); the screens for controlled trials and for showing
evidence in Measure are a design proposal, not built yet (see "Screens, to design").

## Why

Until U1, a session was recorded only when the device reported APU watts, and it counted for anything only when the
panel's old state said "optimized" and the graphics file matched the goal. A game whose graphics SweetSpot can't
read, or a device without power telemetry, left no useful history, and a value still waiting to be written (a power
or FPS limit pending in Steam's profile) could be read as the one in effect.

## Observation first, then three independent uses

Every session of at least 5 minutes with at least 5 FPS readings is **recorded**, with or without APU watts. On top of
that record, `py_modules/advisor/evidence.py` decides, each on its own and always with a reason when it refuses:

| Use | Needs | Typical refusals |
|---|---|---|
| FPS against the target | not mixed, ≥ 5 min, ≥ 5 FPS readings, an explicit FPS target (a verifiable FPS limit isn't required) | `mixed`, `short`, `few_samples`, `no_target` |
| Energy comparison | the FPS test; APU watts with ≥ 10 readings; the same context at the start and at the close; an effective power limit known (not pending, not an external Auto-TDP, not moved by the player); graphics known to stay the same: confirmed values (high confidence), or, when opaque, a controlled trial the player confirmed (low confidence) | `no_watts`, `coverage`, `changed:power`, `changed:plugged`, `limit_pending`, `auto_tdp`, `limit_unknown`, `player_changed`, `graphics_unknown` |
| Learning the graphics | the FPS test; the graphics confirmed at the goal's values; goal, target, FPS limit and graphics unchanged (plugging in or the power limit moving don't matter here); the FPS limit not pending | `graphics_unconfirmed`, `not_at_goal`, `changed:gfx`, `changed:fps_limit`, `fps_limit_pending` |

A controlled trial never makes graphics learnable: the player vouches that nothing changed, not for the values.

## The session's context

Taken once the session is past the warm-up (Steam writes the game's profile a few seconds after launch, and the
first minutes are menus) and again at the close (`_session_ctx`):

- goal and explicit FPS target;
- the FPS limit and where it comes from (`_fps_limit_now`): `confirmed` (Steam's profile holds it, as Steam said),
  `saved` (a non-Steam shortcut: Steam has no per-game profile for it), `unverified` (saved by an older version, never
  handed to Steam), `pending` (waiting for Steam: never the effective value, never evidence) or `none`;
- the power source and its effective limit (`_power_now`): Panel de Control (only while the panel's observation is
  still valid under U1's contract, with whether its Auto-TDP is on; an old or missing one gives no limit and Auto-TDP
  unknown, and energy isn't compared: `limit_unknown`, `auto_unknown`), Steam's profile (as Steam confirmed it), SweetSpot's helper (as written), or none; a value
  waiting is `pending`, never effective;
- whether the console was plugged in;
- the graphics: `confirmed` (SweetSpot reads the raw values it can write, leaving out the ones the game rewrites
  itself: a fingerprint, and whether they are the goal's; a preset captured from the game's menu is never "the
  goal's"), `opaque` (a settings file it can't interpret: its fingerprint, for the trace), or `unknown` (also when any
  value can't be read).

Comparing the start and the close misses a change undone before the close (40 → 30 → 40 FPS from Steam's
slider, a charger plugged in and out). So the running session also notes what it is played with as it may change
(`_note_ctx`): the FPS limit in force or on its way (Steam's profile, including the player's own changes; a
shortcut's saved one; the player's value even while a write of SweetSpot's is pending; the profile turned off),
Steam's power limit (the player's slider too, whether SweetSpot owns the power or not), Panel de Control's limit and
Auto-TDP as the panel sees them, and plugged in or not (both ways; a battery state that says neither gives no
baseline). The priority and FPS target are a choice that changes nothing by itself while playing: looked at and put
back, the session is unchanged; changed by the close, the start and close comparison catches it. A value different from the one seen before marks it changed for
the rest of the session (`varied`), even if it goes back; the same value again (a repeated notice, Steam confirming
what SweetSpot handed it) changes nothing; the baseline is taken at launch, after the profile is handed to Steam.
The effect:

| Changed while playing | Session |
|---|---|
| FPS limit, the game's Steam profile turned off, or (by the close) priority or FPS target | observation only (`mixed`): history kept, no Measure group, no evidence, nothing learned |
| plugged in or out, power limit | FPS, Measure and graphics learning kept; no energy comparison, no power votes (`changed:plugged`, `changed:power`) |

Plugged in all along is a stable context of its own: still energy evidence there. What can't be noted while
playing: a graphics setting changed in the game's own menu and changed back before the close (SweetSpot only reads
the files at the warm-up and the close), and a change in Panel de Control's own menu without SweetSpot's panel open.

At the close the context is taken first and only then is Panel de Control's observation made old (the player may
have moved its limit while playing): the next session needs a new look from the panel. A limitation stays: a change
made in Panel de Control's own menu during a session, without SweetSpot's panel open, can't be seen.

The context is taken at the first sample past the warm-up while a single game runs (retried on the next sample if it
fails). A session without it (the plugin reloaded mid-game and the session ended within the warm-up, or two games at
once) is an observation only: `changed:unknown`.

Battery drain counts as measured only when the console was never plugged in during the session (`plugged_any`,
noted by the sampler), not only at its start and end.

## Comparing energy

`evidence.compare(a, b)` compares two sessions that may both be compared and share everything but the power limit:
goal, target, FPS limit, plugged in, power source, game build, and the graphics fingerprint (or the same trial scene).
It returns both limits, both APU watts and FPS, the differences, whether each reached its target, the confidence, and
a trace (both sessions and the context). `energy_evidence(appid)` lists each session's verdicts and the comparable
pairs. Until the controlled-trial screen exists, no session carries a trial, so games with opaque graphics can't be
compared yet. **Observation only**: nothing is learned, proposed or applied from a comparison until block 01 (smoothness),
02 (application results) and 03 (persistence by context) are in place.

## Learning (what changed)

- `_learn_context` no longer reads the panel's state: it uses the game's own facts (graphics confirmed at the goal,
  the FPS limit Steam confirmed equal to the target, the learned power limit in effect). The panel's state is still
  sent (`set_panel_state`) for Decky's contract.
- Graphics evidence never authorises a power change. A session that isn't energy evidence is classified without its
  watts (it can't be "power"-limited) and records a `false` power vote (`pws`, one per graphics vote); `learn.decide` may lower or raise the watts
  only when the two sessions it decides on (the last two with a vote, skipping those without one) are both energy
  evidence. Otherwise the watts stay, and with more watts still available it waits instead of saying the target
  can't be reached. Graphics votes (`kinds`) keep counting. Covered: too few APU/GPU readings, a limit moved mid-game, pending, unknown, external
  Auto-TDP (the recommendation persisted is checked end to end).
- `_learn_from` runs only for sessions that are evidence for learning the graphics. No power reduction is learned
  from a session whose graphics weren't confirmed. An improvement counts as in place (no longer "new") only when such
  a session is learned from. Non-Steam shortcuts (FPS limit saved) and games with an older version's FPS limit
  (unverified) keep learning as before; a limit pending in Steam doesn't.
- `learn.classify`: a session between 90 % and 97 % of its target (55 of 60) is `near`: nothing changes, nothing is
  saved, and it never counts towards "settled". Saving power needs the target reached (97 % or more). The rest of
  the performance rules (lows, CPU-limited from GPU readings, the check step) are block 01's.

## Measure

Each session records the priority and FPS target it was played at (`goal`, `target`), whatever graphics preset was
applied: a game without a profile, with nothing editable or a shortcut counts in Measure like any other. When either
changed mid-game the session is attributed to neither (`None`). Older sessions keep counting as before (what Optimize
applied, else their graphics preset; without a target, the priority's automatic one).

Every average is per metric, over the sessions that have that metric and their own minutes (`_wavg`): APU watts
over the sessions that measured them; none, and the value is `None` (no watts and no hours shown, never "0 W").
`get_sessions` (per preset and per priority and target), the update regression check and the evidence all follow
this rule. A GPU reading is kept only with at least 10 samples.

## Screens, to design (not built)

1. **Controlled trial** (graphics SweetSpot can't read): from the game's panel while it runs, "Compare energy in a
   controlled trial": the player names a scene or route, confirms settings and scene stay the same for the whole
   session, and plays it at two power limits in two sessions. Backend: `controlled_trial(appid, scene, confirmed)`.
2. **Evidence in Measure**: per session, what it was good for (FPS, energy, graphics) and why not, in plain words; and
   the comparable pairs with their trace and confidence ("low: the scene was confirmed by you").

Both need the design round (screens, blind review, owner validation) before any interface change. Proposal:
[docs/design/u2](design/u2/README.md) (revision 2, pending validation).

## Comparing two power limits: design of the temporary limit and its recovery (not built)

The player-facing name of the controlled trial is "Comparar dos límites de potencia". Its screens are in
[docs/design/u2](design/u2/README.md) (revision 3). Nothing here is implemented: this is what the backend must do
before any screen promises it.

### Trial state, linking and no mixing

- A trial is a record of its own per game (`trials.json`, written atomically like the other data files), not a flag on
  the running session: `{id, appid, state, scene?, created, limit_a, limit_b, original, build, goal, target,
  fps_limit, plugged?, session_a?, session_b?, restore?}`. `id` is a random token, so the two sessions are linked by
  it, never by the scene name (which is optional and only for the player). `evidence._key` uses `("trial", id)`.
- One trial per game at a time; starting another cancels the first (restoring its limit first). A session belongs to
  a trial only if the trial was armed before the game opened ("Preparar partida N"); a session with the game opened
  without arming it is an ordinary session and never joins the trial.
- Session 1 stays valid for the trial while its context holds: same build, goal, target, FPS limit and power source.
  Any of those changes invalidates the trial (the player starts again); a discarded session 2 can be repeated alone.
- The minimum for a trial session is 10 minutes played and the normal evidence minimums (5 FPS readings, 10 APU
  readings from minute 4). Time counts from the game's launch for session 1, and from the moment the lower limit is
  confirmed for session 2. The 10-minute notice uses the same clock.

### The temporary limit

1. **Save before writing.** When session 2 is armed and the game opens, read the effective limit and the owner (Steam
   per-game profile, steamos-manager, helper). Store `original = {value, source, read_at}` in the trial record and
   flush it to disk before any write. If the limit can't be read, don't start: say so.
2. **Write and confirm.** Write `limit_b` through the same path Optimize uses (numbered Steam requests, U1's
   `steam_req`); session 2 counts only once Steam confirms `limit_b` as effective ("aplicación pendiente" until then;
   a failure ends session 2 with nothing to restore).
3. **Restore** on: game close, cancel, another game opening, the plugin starting with a trial in state `active` or
   `restoring` (reboot or crash), and the next launch of the game. Restore writes `original.value` and waits for the
   confirmation. The screen says "Esperando a que Steam confirme 15 W" until it arrives; it never says the limit is
   back before that.
4. **Respect later changes.** Before restoring, read the effective limit: if it isn't `limit_b` any more (the player,
   Panel de Control or another plugin changed it), don't write: record `restore = {skipped: "changed", value}` and
   tell the player their value was kept. SweetSpot's own later Optimize counts as a change too.
5. **Failure.** If the restore fails (Steam refused, no confirmation in time), state `restore_failed` with the
   original value, the current value if it can be read, a retry, the safe exit (the player sets it in Steam's
   Performance menu, or turns the per-game profile off), and a retry on each launch of the game until confirmed or
   superseded by a change of the player's.
6. **Unexpected power-off.** On the next start, a trial in `active`/`restoring` is resolved before anything else: read
   the limit; still `limit_b` → restore as above; something else → keep it (changed); can't read yet → retry on the
   game's next launch and show "no lo puedo leer todavía". Session 2 doesn't count (cut short).
7. **Power owned by someone else** (Panel de Control or another plugin): SweetSpot never writes. The player sets both
   limits there; each session counts only if SweetSpot saw the limit (valid observation) with Auto-TDP off. The result
   screen reminds the player to put back their limit and Auto-TDP if they changed them.
8. **No useful telemetry** (no APU readings in recent sessions): the action isn't offered.

### What #73's backend lacks for this

- A persistent trial record and its states (`armed_1`, `active_1`, `armed_2`, `applying`, `active_2`, `restoring`,
  `restore_failed`, `done`, `cancelled`); today `controlled_trial` only tags the running session with a scene name.
- Linking by trial id instead of scene name, and refusing to compare sessions of different trials.
- Arming before launch and attaching only the next launch's session; session minimum of 10 minutes for trials.
- Saving the original limit before writing, writing `limit_b` with confirmation, restore with confirmation, the
  "changed since" check, retries on launch and resolution at plugin start.
- Telling whether APU telemetry is useful for a game before offering the trial (recent sessions with ≥ 10 APU
  readings).
- A notice at 10 minutes (the frontend's toast) and the trial state in `get_game` for the panel.

## Tests

`tests/test_evidence.py` (pure: each reason on its own, opaque graphics and trials, traceable comparison that
abstains on doubt, 55 of 60 never saves). `tests/test_clean_install.py`: `fps_recorded_without_watts`,
`missed_target_never_saves_power`, `missed_target_never_saves_power_end_to_end` and `missed_target_never_settles`
are required now; `energy_evidence_without_editable_graphics` is plan U2's output end to end (two controlled trials
compare, at low confidence, with a trace; no trial, a limit moved mid-session or too few readings don't; FPS-only is
kept; nothing is learned; a pending limit isn't effective; a plugged-in moment drops the battery reading).
