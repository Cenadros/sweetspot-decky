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
once) is an observation only: `changed:unknown`. So is one whose FPS had already been read past the warm-up when it could be taken: what's
noted by then may not be what they were read at (`tests/test_late_context.py`). Only readings that count (`performance.readings`) and are this
game's: the other one's, or those of the minute after waking up, take nothing from it. It's a loss taken on purpose: a long session that began with another game open proves nothing, though nothing had
changed, and has to be played again to verify or to teach. It keeps its figures and its target in Measure.

Battery drain counts as measured only when the console was never plugged in during the session (`plugged_any`,
noted by the sampler), not only at its start and end.

## The performance verdict (block 01)

`py_modules/advisor/performance.py` is the only place that says whether a session held its FPS target. Measure, the
learning between sessions, the game's state (docs/CAPABILITIES.md) and the in-game warning read it from there. Pure and
with every number in one place: **they're hypotheses, to be calibrated with real sessions in block 09**.

**What is read.** While the game is on screen, 4 s of FPS every 30 s or so. If Steam says it's on another one at some moment of those 4 s, or none, that reading is left out, also when the game's back by the
end: what isn't drawn meanwhile would look like a freeze (`lab.ts`, `whileOn`). Steam is asked every 250 ms, and as the reading begins and ends: gone and back between two of those looks isn't seen, nor is anything
Steam doesn't tell (its side menu over the game, if it still gives the game as the one on screen). Such a reading counts as before. If Steam can't be asked at one of them, or its list of what's open isn't there, the reading is left out, and the next one is tried: only a list
without the game is a close, and then the reading doesn't count though Steam still gives it as the one on screen. A reader that never answers leaves that game with
no more readings until the plugin is loaded again: another one isn't begun beside it. A *reading* is: the average, the slowest
half-second of those 4 s, how many half-seconds it had, when, who read it (`gamescope`, or `panel`: Power Control, when
gamescope doesn't answer) and how long the console had slept by then. The slowest half-second is **not a "1 % low"**, of
the session or of the reading, and is never called one. Power Control's comes at another grain, so it isn't judged.

| | Rule | At 60 FPS |
|---|---|---|
| Counts | after 240 s played, and not within 60 s of waking up; at least 5 readings over 120 s or more, by one reader | |
| `below` | the median reading is under 98 % of the target, whatever else is known | 58.8 |
| `unstable` | the median is there, but over 10 % of the readings are under 95 % of the target, or the 10th percentile of the slowest half-seconds is under 80 % | 57 · 48 |
| `met` | median and stability, both measured | |
| `reached` | the median is there; stability can't be told (Power Control's readings or sessions from before this block) | |
| `unknown` | too few readings, a short session with one bad moment, two readers that contradict each other, or something changed while playing: target, priority, FPS limit, **power limit**, graphics, or it isn't known that they didn't | |

- With fewer than ten readings, one bad moment (a loading screen) is a tenth of the session or more: it proves neither
  that the game is smooth nor that it isn't. Such a session says nothing (`unknown`, `one_dip`). Two are `unstable`.
- A freeze counts for as long as it lasts within the reading: the half-seconds with no frame are the late frame's, also
  when it's still frozen at the end.
- **Two readers in one session** (gamescope stops answering for a while): it's judged by gamescope's readings if they
  cover enough by themselves, and lows are never mixed. But the others must not say otherwise: if all of them together,
  or the other reader's five or more by themselves, disagree about the median or the share of poor readings, the session
  says nothing (`sources_disagree`), neither held nor missed. The session's own FPS stays the median of all of them, and is what the history
  shows; what compares sessions to check a graphics step goes by the verdict's (`performance.judged_fps`).
- Lows the verdict couldn't use (another reader's, two readers', or a reading without its own) aren't shown in Measure nor put
  next to another session's (`evidence.lows`). Nor are a guided comparison's if some reading was left out after waking up: a
  window saved before had them all and doesn't say which. Since then a trial's window leaves out the FPS readings its verdict does,
  and the APU readings of the same minute after waking up (`performance.waking`). The session's record keeps its figure.
- `fps`, `stable`, `poor`, `low`, `source`, `n`, `span` and what was left out and why go with the verdict, in the
  session's record (`perf`). Unknown is never read as fine.
- A session that ends before five readings past the warm-up keeps what was read, marked `warm`: listed as history
  ("few readings"), in no average. Before, its menus and loading stood for the game.
- **The probable cause is another question** (`cause`): the whole power limit used (and not at 94 °C on average), the GPU
  busy, or *pending*. A GPU with room doesn't prove the processor is what's short, and nothing SweetSpot reads can: it
  never says so.
- **Two sessions that agree, played the same way** (`evidence.same_config`: build, target, FPS limit, power limit,
  graphics, plugged in or not) decide the game's state: both `met`, the goal is met; both `below`, it's missed. Anything
  else says what's missing (`stability_unknown`, `unstable`, `not_enough_sessions`, `power_unknown`, `graphics_unknown`).
- **What isn't known matches nothing, not even itself.** Graphics count as known when SweetSpot reads their values, or
  when it can't interpret the file but it's the very same one (its fingerprint). With no file, or one that went away, the
  session keeps its own verdict and confirms no other: such a game stays "Applied · not checked". Power Control's limit is known only if SweetSpot's panel was
  opened at some point of the session; its Auto-TDP is a way of playing of its own. When SweetSpot knows of no limit
  of the game's own (none, or one the player set in Steam), the watts in force while it ran count (`watts_on`), and the
  state goes by the ones it was last played with. A session plugged in or out half way is of neither kind. So with Power Control
  the state can be claimed only after SweetSpot's panel has been opened since the last session.
- The warning while playing (`live_dip`: 4 of the last 6 readings, and their average, under 90 %) is about right now. It
  is never the session's verdict, and starts after the same warm-up. The six are in a row: a suspension, or 60 s played without
  a reading (the game wasn't on screen, or couldn't be read), starts them again, and the minute after waking up isn't
  counted either. Another FPS target or limit starts them again too, as soon as it's seen (by the next reading, the panel, the slider itself or Steam's word of the limit), and another target takes its card away for good. A player who's out and back between two looks (30 s apart) isn't seen.
- An FPS limit that the player moves in Steam while playing marks the session (`varied`) unless it's known that there was that one already: by Steam's word (`confirmed`) or, for a
  non-Steam shortcut, by the one `saved`. Without one, with one saved by an older version (`unverified`) or with a request that waits (`pending`), what there was isn't known: the
  first word of it is a change whatever its value. From then on it's the limit there is, for that session and its in-game warning, until Steam confirms another; a request that
  waits, is refused or is answered late to another one doesn't take its place. The warning also goes by the last limit confirmed while another waits. In a profile SweetSpot doesn't
  keep nothing is saved of it: a limit that was there all along, or from an earlier session, isn't seen.

- **Who an in-game warning is for.** One that arrives once its game is closed, or with another on screen, isn't shown. If Steam doesn't say what's on screen, it is. Pressing
  one opens the panel only if Steam says that its game is the one on screen, as it's pressed and again right before opening. Heat and battery that weren't shown are looked at again
  once the game's back, and warned of if it's still so. The FPS one isn't: its card stays in the panel while that session lasts.
  A game closed and opened again is told by the backend's word that it opened (`started`). An FPS reading, or an answer, that was
  on its way as it arrives is left out, and the next reading is the new session's. Until that word arrives neither can be told from the new one's: with the game on screen all along for
  Steam, one reading could be taken in by the new session and one warning be shown. Nor can a reading already sent be called back. Pressing that warning opens that same game.

What can't be seen: a graphics setting changed in the game's menu and back; a cutscene or a menu with its own frame rate
(readings of it count); a game whose settings file changes by itself all the time and can't be interpreted never gets a
verdict (its graphics aren't known to have stayed the same).

## What a verification is tied to (block 03)

Two sessions prove the same thing only if all of this is the same and known (`evidence.same_config`): the game's version,
the console, its own screen or an external one, the game's resolution, the charger, the priority, the exact FPS target, the
FPS limit, who sets the power and its limit, and the graphics' fingerprint. Any of them changing means starting to measure
that way; going back finds what was measured.

| | Where from | Not known |
|---|---|---|
| Version | Steam's build; for a non-Steam game, the size and date of the program it opens (a launcher's, if it opens one: an update of the game inside isn't noticed). As it's launched, while playing and at the close | no proof: updated under it, or lost at the close, the measurement stays and is no version's |
| Console | the device's model | always known (`generic` for any unknown one) |
| Screen | whether one is connected outside | no proof |
| Resolution | the game's settings, when they say it by a known name and once | no proof, no margin spent: see below |
| Charger | the battery's state, from start to end | no proof: when the battery doesn't say, its charger is asked; if neither can be read, even for a moment, it's neither plugged in nor on battery. A machine with no battery is plugged in |
| Graphics, limits | as before | no proof |

- **The screen isn't the resolution.** The screen is where it's shown (the console's own, or an external one); the
  resolution is what the game's settings ask for. It's never worked out from the screen. Not known: nothing says it, it's a
  percentage, a place in a list or anything but a whole plain number, the file says two, or its window is borderless (or it
  can't be told that it isn't) and follows the desktop. The same rule goes for what a goal would write.
- **Not known goes with not known on the same screen, to group and to estimate, never to prove.** Those sessions count in
  Measure and may correct what doesn't hold; they don't verify, nor spend margin (fewer watts, better graphics), and two of
  them compare with low confidence. The game's state says so. Once known, it takes two sessions of its own.
- Docking or plugging in half way makes a session of neither: it's history, and nobody's lesson.
- A game with no power limit of its own goes by the watts in force as it was played, which never count as a limit's.
- Sessions go in the order they were played, whatever the clock said.
- **Learning and what's recommended are kept apart for each screen, resolution and charger** (docs/USER_JOURNEY.md). Changing
  any of them applies nothing by itself. What waits to be written is written only while it's still today's proposal; going
  back before then, it stands. If the screen or the charger can't be read just then, it's neither written nor forgotten: it waits.

### Limits of this

- Many games don't say their resolution in a way SweetSpot reads, so they stay "Applied · not checked" however much they're
  played. Reading more of them is work for each settings format, never for a title.
- Steam's own "game resolution" for a game and an upscaler SweetSpot doesn't recognise can't be seen: a known resolution is
  what the game asks for, not what's drawn.
- Two external screens are one: which one, or its resolution, isn't read.
- The notice after a game's update compares sessions whose resolution may not be known: it's a warning, not a proof.
- The power limit that waits is checked against the learned watts, not the resolution by itself.

- **`evidence.json`** (`proofs.py`, `"_v": 1`) keeps what was measured by the way it was played: the last six sessions, the
  counts and the best result of each way, up to 40 ways a game. `sessions.json` holds the last 30 of a game whatever they
  were at, so playing at another priority used to push the proof out. It holds no paths, names or text.
- It's made from the history when it isn't there. A damaged file is kept whole aside (`….damaged-<date>`) and made again,
  a newer version's is never touched, and one that can't be read now is never written over. The same goes for
  `sessions.json` and `tune.json`. An older SweetSpot ignores it.
- **Sessions from before block 03 don't say where they were played**: they stay in Measure as history and prove nothing.
  A game that was "Optimized" says "Applied · not checked" until it's played twice more, if its resolution is known.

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
- `learn.classify` (block 01) starts from the performance verdict: only a `met` session is `spare` or `ok`; `near` (90 %
  to 98 % of the target), `unstable`, `reached` (stability unknown) and a miss save nothing, raise nothing and never
  count towards "settled".
- Each vote is one entry with its FPS, its energy evidence and what it was played with (`votes`), so nothing gets out of
  step; only votes from sessions played the same way are read together. A session that can't say isn't a vote. The
  votes of earlier versions (`kinds`, `fpss`, `pws`) are dropped: they don't say how smooth it was.
- **What was spent goes back first.** When two sessions no longer hold after SweetSpot lowered the watts or raised a
  setting, the latest of the two is undone, whatever the cause is; watts that didn't hold aren't offered again until the
  game is updated. A proposal to spend that hasn't been applied is withdrawn by one session, played the same way, that
  doesn't hold, also after an update of the game, and also if an earlier version made it. A setting raised that didn't
  hold isn't raised again until an update. An update keeps the way back: what was spent is still in place.
- "Settled" is looked at again: two sessions in a row that don't hold, or another way of playing, reopen it. One session that
  nobody knows how it was played (`same_config` is None: its power limit still waits for Steam, or Power Control's wasn't looked at) is neither: it's settled as it was.
- The first graphics step down is kept if it gains 6 % or brings both sessions to the target. (Today a step is only tried
  under 90 % of the target, so reaching it is always over 6 %: the rule matters if 09 tries steps from closer.) Whether
  they were smooth is said apart; heavier graphics wouldn't make them smoother.

## Measure

Each session records the priority and FPS target it was played at (`goal`, `target`), whatever graphics preset was
applied: a game without a profile, with nothing editable or a shortcut counts in Measure like any other. When either
changed mid-game the session is attributed to neither (`None`). Older sessions keep counting as before (what Optimize
applied, else their graphics preset; without a target, the priority's automatic one).

Every average is per metric, over the sessions that have that metric and their own minutes (`_wavg`): APU watts
over the sessions that measured them; none, and the value is `None` (no watts and no hours shown, never "0 W").
`get_sessions` (per preset and per priority and target), the update regression check and the evidence all follow
this rule. A GPU reading is kept only with at least 10 samples.

## The Measure tab (block U2.1, built)

Built from the approved design (docs/design/u2, screens 01–09 and the reasons of screen 24), read-only: it changes no
setting and no power limit, starts no trial and recommends nothing. In order: the session being played, a summary,
the observed differences, the compact history and, with A, each session's or comparison's detail. Nothing is shown
for the power comparison trial (U2.2 and U2.3).

The read contracts grew without losing a field:

- `get_sessions(appid, goal, fps)` echoes `appid`, `goal` and `fps`; `group` adds `n_w` (sessions with APU watts),
  `n_cmp` (sessions whose power use can be compared), `reached` (since block 01, sessions that held the target smoothly; `states` counts each verdict; counted
  apart from a valid measurement), `reach_pct` and `n_hist` (history-only sessions, in no average); each history
  session adds `sid` (its identity, `evidence.sid`/`sids`: the time is only to the minute), `ev` (`evidence.assess`,
  fresh), `gk` and `tgt` (the priority and target it counts at), `reached` and `legacy` (recorded before U2). An older
  session counted at its priority's automatic target says so (`ev.fps.attributed`), and its power and graphics say
  that its context wasn't saved (`changed:unknown`) rather than "no target". `live` adds `warmup_min` and `save_min`.
- `energy_evidence(appid, goal, fps)` echoes the same three and adds `observed` (`evidence.observed`): comparable
  pairs at two different power limits, at that priority and target, newest first, each session in one comparison at
  most, with `sids` naming its two sessions, their lows, minutes and `pct_w`.

`n_cmp` counts sessions fit to be compared, each on its own; a comparison also needs a pair that matches in every
other context at two different limits, and the panel says so when there is none. `get_sessions` adds `sids` (every
session's identity) so a comparison is shown only against the history it comes from. The update regression notice
(`regress`, kept under its old name) finds the game's two latest builds over all its sessions first, then compares
only sessions of those builds at the same priority and FPS target and in the same known context
(`evidence.regression_key`: FPS limit and who holds it, power in force and whose it is, plugged, graphics fingerprint, console,
screen and resolution; nothing changed, noted as varied, pending or under an Auto-TDP), ≥10 min on each side; otherwise it
abstains. Two that aren't known aren't the same, so without a known resolution there's no notice. Nor is a session compared that
was all warm-up, that names two versions of the game, that says it had fewer than five FPS readings, or that has something damaged or impossible in what it's compared by
(FPS or a limit of nothing or less, a target below 0, any of them of ten thousand and more; a size out of 200 to 16000 a side; whose FPS or power limit it is not known; a context that says another
priority or target than the session); watts that can't be, or with no reading behind them, are left out and the FPS still count; the history goes on (`evidence.legible`); sessions from before a context was
recorded, or where, are compared only among themselves, with the same power limit and situation (battery, plugged in, TV) if they say any. One whose context
couldn't be read isn't one of those: it isn't compared. Watts aren't
needed, and W are given only when both sides measured them. It names its `goal` and `target`; with goal and fps it is
that view's only, and the panel shows it (and the tab's mark) only for the view on screen, as a neutral observation
that doesn't name a cause nor suggest a change. FPS are shown with their decimal, as recorded, so a reading and its verdict never disagree.

A failed refresh keeps the last good answer of the same view, marked as not updated with a retry; the session being
played is hidden meanwhile rather than frozen. Recovering clears the mark (`settle`).

The panel (src/measure.ts) only picks which of the backend's reasons each row shows: a row warns about its own
session (history only, a missed target, a reason that session can't be compared); reasons that belong to the game or
the device (no watts, graphics unreadable, limit or Auto-TDP unknown) are said once, in the summary. Each answer is
used only for the game, priority and target on screen and only if no newer request is pending: a late answer is
dropped.

## Screens, to design (not built)

1. **Controlled trial** (graphics SweetSpot can't read): from the game's panel while it runs, "Compare energy in a
   controlled trial": the player names a scene or route, confirms settings and scene stay the same for the whole
   session, and plays it at two power limits in two sessions. Backend: `controlled_trial(appid, scene, confirmed)`.
2. **Evidence in Measure**: per session, what it was good for (FPS, energy, graphics) and why not, in plain words; and
   the comparable pairs with their trace and confidence ("low: the scene was confirmed by you").

Both need the design round (screens, blind review, owner validation) before any interface change. Proposal:
[docs/design/u2](design/u2/README.md) (revision 3, approved with adjustments). Built: Measure (U2.1) and comparing two power limits
(U2.2 engine, U2.3 interface), below.

## Comparing two power limits: design of the temporary limit and its recovery

The player-facing name of the controlled trial is "Comparar dos límites de potencia". Its screens are in
[docs/design/u2](design/u2/README.md) (revision 3, approved with adjustments). The engine and recovery are built
(block U2.2, below: "The trial engine as built"); its interface is block U2.3, not built. No screen may promise what
this section doesn't deliver.

### Product decisions (owner)

- **Second limit:** by default one power step below the first, the step the device supports (`_tdp_step()`), and
  configurable by the player within the device's allowed range (`tdp_range`), never above the first limit.
- **Games:** offered for any game whose sessions give useful APU telemetry, graphics readable or not. Readable
  graphics are checked as in normal sessions (fingerprint unchanged); unreadable ones rely on the player's
  confirmation (low confidence).
- **Session 1** stays valid for up to 7 days, and stops earlier on any incompatible change: game build, goal, FPS
  target, FPS limit, power source, or plugged state of the session.
- **Restore retries** are controlled (below), with a persistent notice until resolved and a manual way out; a later
  change by the player or another plugin always wins.

### Trial record, linking and no mixing

- A record belongs to a game, not to an app id: `who` says which, and a shortcut's is kept under its id and its game. While
  the id stands for another one, or it can't be told, nothing is read, written or shown for it (docs/design/u4/F2.md).
- One record per game in `trials.json` (atomic writes, like the other data files): `{id, appid, who, state, scene?,
  created, expires, limit_a, limit_b, context{build, goal, target, fps_limit, source, plugged}, session_a?,
  session_b?, power{original?, owner?, request?, sent_at?, confirmed_at?, read_back?}, restore{...}}`. `id` is a
  random token: sessions are linked by it, never by the scene name (optional, only for the player).
  `evidence._key` uses `("trial", id)`; `compare` refuses two sessions with different trial ids, and a trial
  session is never compared with an ordinary one.
- One trial per game at a time. A session joins a trial only if that trial's session was armed before the game
  opened ("Preparar partida N"); opening the game without arming it gives an ordinary session.
- States: `armed_1`, `active_1`, `armed_2`, `applying`, `active_2`, `restore_pending`, `restore_on_launch`,
  `restore_failed`, `done`, `cancelled`, `expired`.

### Timing: the same rule in both sessions

- Each session's **valid window** starts when both hold: the game has run 4 minutes (warm-up) and that session's
  limit has been **confirmed effective** (session 1: the player's current limit read back; session 2: the lower limit
  read back after Steam's confirmation). Samples before the start are excluded.
- A session counts with **10 minutes of valid window** and the normal minimums inside it (5 FPS readings, 10 APU
  readings). The 10-minute notice fires when the valid window reaches 10 minutes. Screens show "tiempo válido N de 10
  min".
- The comparison uses **equivalent windows**: the first N minutes of each session's valid window, N being the shorter
  of the two (at least 10).

### The temporary limit

1. **Before writing, persist.** When session 2 is armed and the game opens: read the effective limit and its owner
   (Steam per-game profile, steamos-manager, helper, another plugin). Store `original = {value, owner, appid,
   read_at}` and the request about to be sent (`request = {value, req, appid}`) in the trial record and flush it to
   disk before any write. If the limit or owner can't be read, or the owner isn't SweetSpot's to change, don't start
   and say so (the other-plugin case is the manual variant).
2. **Send, confirm, read back: three different facts.** Sending a request (`sent_at`) proves nothing. Steam's numbered
   answer to that request (U1's `steam_req`) is the confirmation. Then the effective value is **read back** from the
   system (`read_back`), never taken from SweetSpot's cache of what it sent. Session 2's window starts only after
   the read-back shows `limit_b`.
3. **A write without confirmation may have been applied.** Cancel during `applying`, a lost answer, a plugin restart
   or a power-off while `applying` all go to recovery, exactly like `active_2`: the record says a write was sent, so
   the limit may be `limit_b`.
4. **Recovery** runs on: game close, cancel (any state from `applying` on), another game opening, plugin start with a
   record in `applying`, `active_2`, `restore_pending` or `restore_on_launch`, and the game's next launch. Steps:
   read the effective value first;
   - it is `original` → nothing to write: `done` (confirmed by the read-back);
   - it is `limit_b` → send `original`, wait for the numbered confirmation, read back; `done` only when the read-back
     shows `original`;
   - it is something else → a later change by the player or another plugin: **don't write**; record
     `restore = {skipped: "changed", value}` and tell the player their value was kept;
   - it can't be read now (Steam applies the per-game profile only when the game loads) →
     **`restore_on_launch`**: "Restauración pendiente de abrir el juego". Not a failure, not announced as restored;
     resolved on the game's next launch by the steps above.
5. **No closing by timeout.** A missing answer doesn't end recovery as success or failure: the state stays
   `restore_pending` and is checked again on the next trigger.
6. **Real refusal** (Steam answers the numbered request with a failure, or the read-back after a confirmation still
   shows `limit_b`): `restore_failed`, with the original value, the current value if readable, a retry, and the
   manual way out (Steam's Performance menu for that game, or the per-game profile off). Retries: on every launch of
   the game and every plugin start, at most once per trigger; after 3 refused attempts the automatic retries stop and
   only the persistent notice and the manual retry remain. Any later change by the player ends it (respected).
7. **Unexpected power-off:** on the next start, the record is resolved before anything else (step 4). Session 2
   doesn't count (cut short). What can be checked is said plainly: the value read now, or that it can only be read
   when the game opens.
8. **Limitation:** if the effective value can't be read at all on a device (no read-back path), the trial isn't
   offered: SweetSpot can't restore safely what it can't verify.
9. **Power owned by someone else** (Panel de Control or another plugin): SweetSpot never writes. The player sets both
   limits there; each session counts only if SweetSpot saw the limit (valid observation) with Auto-TDP off, and the
   result reminds the player to put back their limit and Auto-TDP if they changed them.
10. **No useful telemetry** (recent sessions without ≥ 10 APU readings): not offered.

### The trial engine as built (block U2.2)

`py_modules/advisor/trial.py` is the state machine, its record and the recovery; main.py's `_TrialPort` is what it
reads and writes on the console. No screen yet (U2.3); the contract the screens will use:

- RPCs: `trial_get(appid)` → `{trial, offer, store_ok}` (`trial.view`: state, mode, graphics and confidence, scene,
  next session, both limits, expiry, both sessions, result, original, restore {result, value, refused,
  auto_stopped, why}, last_restore, remind, live {n, valid_s, needed_s, limit, moved, cut, started});
  `trial_prepare(appid, scene?, confirmed?, limit_b?)` ("Preparar partida N", refused while the game runs);
  `trial_set_limit`, `trial_cancel`, `trial_retry` (manual retry), `trial_keep` (manual way out);
  `steam_trial_written` (the frontend's answer). Events `ally_event "trial"`: `window_10`, `restore_on_launch`,
  `restored`, `kept`, `restore_failed`, `state`.
- Offer: not for non-Steam shortcuts (no per-game profile), without useful APU telemetry (recent sessions with
  ≥ 10 readings, or a reading now for a game never played), without a power owner, or without a read-back path.
  Panel de Control → the manual variant (SweetSpot never writes; the result reminds the player to put their limit
  back). Also the manual variant (`note: "profile_not_ours"`) for a game whose Steam per-game profile SweetSpot
  doesn't keep: writing would turn that profile on, and whether it was on before can't be read, so it couldn't be put
  back as it was (safety abstention; the owner may decide otherwise). Readable graphics → high confidence; opaque → only with the player's confirmation, low confidence.
- States: as designed, plus `ready_1` and `ready_2` (a session to prepare: the first again when it didn't count, the
  second after a valid first or a second that didn't count). Session 2 incompatible with session 1 (older than 7
  days, or another build, priority, FPS target, FPS limit or power owner) → `expired`.
- The write (Steam): `trials.json` holds the original {value read from SteamOS Manager, owner, game, time} and the
  request {value, random number, trial id} on disk (fsync) before the frontend gets it. The frontend writes it in the
  game's per-game profile when the game is on screen, in its own queue after SweetSpot's own limits, and answers
  with the trial id, the number and Steam's own values before the write. Only that answer, once, confirms; then
  SteamOS Manager must read the second limit back. SweetSpot's own Steam cache (`steam`, `steam_pending`) is never
  touched by a trial. With SweetSpot's helper the helper's answer is the confirmation and its `get` the read-back
  (the limit from before is saved first, as for any of its writes).
- The window: from the first tick with ≥ 4 minutes played and the session's limit read effective (session 2: the
  second limit read back); APU readings are kept with their time for it; the session's FPS, watts and readings are
  the window's, whole minutes only; changes noted before the window don't count, any after it does. Session 2 also
  needs a comparable pair with session 1 (`evidence.compare` with `win`: equivalent windows, `window_min` in the
  trace) at a lower limit.
- Recovery as designed (read first; original → done; second limit → send the original, once per trigger and one
  attempt at a time, Steam's values from before when known; other → kept; unreadable → `restore_on_launch`; Panel de
  Control → no write, with a notice; 3 refusals → automatic retries stop). Two refinements after the independent
  review: while the second limit's write has neither an answer nor a confirmed restore after it, the original read
  proves nothing (the write may still be queued): the restore is sent anyway (the frontend keeps only the last request
  per game, so it replaces the queued one) and only its confirmation, or the original read at 3 launches, settles it;
  a value read right after SweetSpot's own confirmed write (rounded or clamped) is SweetSpot's (`applied_as`) and is
  put back, never kept as someone else's.
- After Codex's review of ba6b72e: (1) a value read after SweetSpot's confirmed write counts as SweetSpot's
  (`applied_as`, put back) only with proof: within one device step of the request, nothing but the original and that
  value read since, and no change by the player noted (`note_player`, from Steam's own notice of the slider moving);
  otherwise it is kept and the player is told (`kept`). A value the player set is kept even when it equals the
  second limit. (2) The frontend's trial queue (`src/trialqueue.ts`) asks the backend right before writing
  (`steam_trial_check` → `Engine.check`: this game, this trial, this request number and value still standing, the
  power owner the original was read from, no player change since, and the system holding what is expected before
  the write: the original before the second limit, SweetSpot's own value before a restore) and writes nothing
  otherwise; a request that no longer stands is voided (never written: the write is then known not applied), and
  every end of a trial, keep, a kept value or a player change drops what is still queued. A restore writes the
  verified original, never Steam's values cached at the write. (3) Recovery never reads or writes through another
  controller than the one the original was read from (Steam ↔ helper, Panel de Control): it waits, with a notice.
  The helper checks the value it expects right before writing. (4) `evidence.compare` pairs a trial's sessions only
  as its session 1 and session 2, each saved as valid (`trial.ok`); `provisional=True` only while session 2's own
  verdict is being judged.
- After Codex's review of 3a63d11: a change of the power limit by the player voids the trial's standing request at
  once in both places, without waiting for anything: in the frontend (`onSettings` → `playerChanged`, before any
  backend answer: the queued and the in-flight request are never written and are answered as voided) and in the
  engine (`note_player` voids the write or the restore that stands, so `check` refuses it even if the drop to the
  frontend is late or lost). A later retry reads the player's value and keeps it.
- A session that starts with a restoration pending and doesn't see it settled before the warm-up ends is played at
  an unknown limit: noted as a power change (never energy evidence) and not learned from. The second limit must be
  within the device's range and below the first. Nothing outside what the console takes at that moment (its model's range
  and what its system says) is written, the original included, nor brought into range (docs/design/u4/F2.md). Triggers: close, cancel, the game's launch, plugin start (also after a
  power-off: a session cut short never counts), another game opening (cuts the session).
- Learning: trial sessions get no learning context (`opt`), are not counted in the panel's session count, and never
  touch the learned power or graphics.

What was verified and how: `tests/test_trial.py` (the engine against a fake console, both devices' power ranges:
every flow and failure above, and a cut after every saved record, with the write sent or not, recovered by a new
engine to the original and idempotent) and `trial_compares_two_limits_and_puts_the_first_back` in
`tests/test_clean_install.py` (the plugin end to end on simulated ROG Ally X and Steam Deck LCD, SteamOS Manager and
Steam faked, including a power-off mid session 2). Simulation only: nothing was run on a console.

Left for physical validation (U2.3 with screens): Steam's real answer and SteamOS Manager's read-back timing on both
consoles; that the per-game profile write lands in the game's profile (when it had to be turned on, it stays on after
the restore, with the original values); the first ~30 s of the game's next launch still run at the second limit
before it is put back (Steam applies a game's profile only while it runs); SweetSpot's helper path (ROG Ally without
SteamOS Manager) on hardware.

### The trial interface (block U2.3)

Built in the Measure tab from the approved mockups (docs/design/u2, screens 10–23). Bench screenshots of the
implemented screens: [docs/screens/u2.3](screens/u2.3/README.md).

- **Who decides.** `src/trial.ts` (pure, `tests/frontend/trial.test.ts`) maps the engine's `trial_get` answer to a
  screen: its texts (i18n keys with their values) and the actions it offers. `src/trialui.tsx` renders it and only
  calls the engine's RPCs (`trial_prepare`, `trial_set_limit`, `trial_cancel`, `trial_retry`, `trial_keep`); it
  never writes a limit and never decides a state. A refused call shows the engine's reason.
- **Screens by state.** No trial: the entry (or screen 22 with the offer's reason; screen 23 for the manual variants,
  Panel de Control or a Steam profile SweetSpot doesn't keep). `armed_1` and `armed_2`: prepared, what happens at the
  next launch. `active_1` (12): limit "checking" until the window starts, then "checked"; valid time from the
  engine's `live`. `ready_1`: session 1 didn't count, with the reason. `ready_2`: prepare session 2 (13); after a
  power-off cut, what was read on the way back (19); a discarded session 2 with its reason (21). `applying` (14),
  `active_2` (15). `restore_pending` (16, also waiting for another controller with the manual way out),
  `restore_on_launch` (17, not a failure), `restore_failed` (18: original, current if read, retry, keep, how to set
  it by hand). `done` with a comparable result (20); `done` without one, `cancelled` and `expired` end without
  numbers.
- **What is never said.** A limit is "checked"/"confirmed" only once the engine has its window or the read-back; the
  original is "back" only with `restore.result == "restored"` (or `last_restore.verified`); a value read that the
  player (or another plugin) set is shown as theirs ("I kept your value"); a result appears only when the engine
  saved a comparable pair; no battery-life extrapolation, no advice, no "best".
- **Reasons.** Every `why` the engine and `evidence.compare` give has a text: the trial's own (`cut`, `refused`,
  `changed`, `voided`, `window_short`, `window_coverage`, `no_window`, `not_lower`, …), `differs:<k>` and
  `changed:<k>` (what changed since session 1), one session's `a:`/`b:` reason (evidence.py's Measure texts).
- **Acknowledging.** "Got it" / "Not now" / "Close" fold only that very state (keyed by trial id, state, reason and
  restore result, kept in localStorage): a restore under way stays as a compact notice, a refused restore can't be
  folded and also shows on the other tabs, the result once closed gives way to a new comparison.
- **Live updates.** `trial_get` every 10 s while the game runs and the panel is open (30 s otherwise) and on every
  `"trial"` event; `window_10`, `restored`, `kept` and `restore_failed` are also toasts. A trial session's own card
  replaces Measure's in-progress card. The trial's chip and line replace the game's in the header on the Measure tab.
- **Preparing needs the game closed** (the engine refuses `running`): the buttons are disabled with the reason while
  it runs. `trial_get`'s offer now carries `current` (the limit read, read only) to suggest the second limit when
  preparing session 1; SteamOS Manager reports the game's own limit only while it runs, so with the game closed it is
  usually unknown and the second limit is picked on screen 13, once session 1 set the first.
- **Contract test.** `tests/test_clean_install.py` (`trial_views_match_the_panels_contract`) saves what `trial_get`
  answers at each step of the simulated trial on both devices (start, both sessions, applying, the restore on the
  next launch, the result, a power-off, a cancel, a session 1 too short) to `tests/frontend/fixtures/trial_views.json`
  (ids and dates normalized, the same on every variant; regenerate with `SWEETSPOT_FIXTURES=1`), and the frontend
  test checks each answer gives the expected screen with every text and value in both languages.

- **Codex review of #77.** The cancel dialog's text comes from `cancelText` (tested in both languages): manual
  never promises a restore and reminds the player to put their limit back (and Panel de Control's Auto-TDP), by the
  trial's own controller (`view.owner`), also on the ended and repeat screens (`view.remind`: manual, session 2
  begun, then ended, cut or cancelled). A limit moved during session 2 is respected: no temporary-limit line, no
  "I'll ask for A back", the limit is read before any restore. `armed_2` promises no value before the original is
  read. A restore says session 2 was saved only when it counted. With no second limit possible (session 1 at the
  device's lowest) session 2 is never offered (`canB` mirrors the engine's `_limit_b_why`): only a way out and how to
  compare instead; a valid second limit near the minimum stays offered.
  The same in the manual variant (main's `_trial_judge` requires session 2 lower there too): with the controller's
  lowest known from the offer's range and session 1 at it, session 2 is not offered (also on the repeat and
  power-off screens, reminders kept); with a lower limit available, or the lowest unknown, it stays offered. A
  session 2 whose limit moved is titled by the limit it started with.

Not covered by the simulated flow (only by hand-built views in the frontend test): `restore_failed`, a restore
waiting for another controller, the manual variants after the start. Not validated on a console: Steam's real
modal, dropdown and text field with the gamepad, the toasts, and the whole flow on Ally X and Steam Deck.

### What #73's backend lacked for this (done in U2.2)

- `trials.json` with the record, states and expiry; linking by id; no mixing in `compare`.
- Arming before launch; the valid window per session (warm-up and limit confirmation, samples before excluded);
  equivalent windows in the comparison.
- Persisting original, owner, game and request before writing; send, confirmation and read-back kept apart;
  recovery from `applying`; `restore_on_launch`; controlled retries; respecting later changes.
- Useful-telemetry check before offering; the 10-minute notice; the trial state in `get_game`.

## Tests

`tests/test_evidence.py` (pure: each reason on its own, opaque graphics and trials, traceable comparison that
abstains on doubt, 55 of 60 never saves). `tests/test_clean_install.py`: `fps_recorded_without_watts`,
`missed_target_never_saves_power`, `missed_target_never_saves_power_end_to_end` and `missed_target_never_settles`
are required now; `energy_evidence_without_editable_graphics` is plan U2's output end to end (two controlled trials
compare, at low confidence, with a trace; no trial, a limit moved mid-session or too few readings don't; FPS-only is
kept; nothing is learned; a pending limit isn't effective; a plugged-in moment drops the battery reading).
