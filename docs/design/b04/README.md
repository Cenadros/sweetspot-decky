# Block 04 · One proposal to show, apply and check

**Built in simulation. Not run on a device.** No new screen; the new texts are below.

## Who decides

`py_modules/advisor/recommendation.py`, pure, from what `main.py` (`_propose`, `_power_part`) brings. The panel sends what only it
sees (Power Control's limit, its Auto-TDP and its suggestion) and shows and writes what comes back (`src/power.ts`). It used to
decide the watts on its own, so the backend had nothing to compare when it hadn't been opened.

First that has something to say:

| Source | What | |
|---|---|---|
| `player` | a limit of theirs in Power Control or on Steam's slider | never written over |
| `local` | learned as it's played now | |
| `estimate` | learned elsewhere or before block 03, and the old lab at its own FPS target | |
| `profile` | the game's profile or the goal's own | |

Power Control's suggestion of fewer watts never decides: it's margin nobody verified. It's told, and not applied.

`{"id", "ctx", "parts": {"graphics", "power", "fps_limit"}}`: `id` is where it's for and what it would leave written.

## Whose the limit in Power Control is

Nothing there says who set it. Two things are kept apart:

- **An intention** (`panel_intent`): what's about to be written. It gives no right over anything; it only keeps an order that's
  being written from being ended by its own value, for a minute at most.
- **What's SweetSpot's** (`panel_left`): one limit, noted once it's written *and read there*, when nothing else explains it
  (`proves` in src/power.ts): it changed from what was there, and it's what was asked (or what Power Control's own range makes of
  it, 25 of 30 W), or what its first accepted step leaves. Power Control keeps a value before applying it, so a
  "no" after an accepted step may have left it there: it's looked at all the same. Cancelled, refused, never answered or never seen, what was its own
  before goes on being so, and a value the player sets afterwards is theirs, also the very one that was asked for.

A limit there is SweetSpot's only if it's of the same kind and has the same watts, or for an Auto-TDP the same target, known. **Any
other is the player's, one from before this was noted too**: those games stop being offered a power change until that limit is
taken off in Power Control. A write that's never answered and lands later is the player's as far as SweetSpot can tell.

What waits for the launch is decided whole by the backend right before it's written (`tdp_pending_now`), with one look and the
limit that's there: the player's ends the order; something that can't be read makes it wait; one that's no longer right isn't
written.

**Steam's profile**: nothing is written until Steam says that the one in use is this game's own (`active_profile_game_id` is the
game on screen: what Steam's own "Use per-game profile" switch shows). It's asked for up to three times, 5 s apart; without an
answer nothing is written, it says "not applied" and it goes on waiting, for as long as the game is on screen and the next
times. Right before writing, Steam is asked for its settings as they are (it sends them to whoever subscribes; there's no other way), so a
limit that loaded late isn't taken for the one from before. If it doesn't answer, no power limit is written over one that
isn't known. If there turns out to be nothing to write, a profile turned on for it is turned off again. A comparison's temporary limit and its
return go by the same rule.

**Steam's slider** is the player's when they move it in the game's own profile, also where SweetSpot only set the FPS limit or
nothing yet. **A limit found in it is SweetSpot's only if SweetSpot has a record of leaving it there** (confirmed by Steam). Any
other counts as the player's. When a game's profile is turned on for the first time Steam copies the general settings into it,
the power limit too, and nothing tells that copy from a profile that was already there: being the same watts proves nothing. So
**with a general power limit set in Steam, SweetSpot leaves the power of a game alone until that limit is taken off in the
game's own profile**. Its FPS limit and graphics go on. A trial's isn't taken for the player's. Turning off the game's own profile, or its power limit, frees it. One set
for every game isn't this one's: SweetSpot's goes in the game's own profile, as ever.

An Auto-TDP is kept as one: everybody's becomes one of the game's own at its FPS target; the player's isn't touched, but for "Lower
to N FPS", when they ask to move it, and it goes on being theirs.

## One look

The screen and the charger are read once for each evaluation (`_one_look`) and once for each check of a write; the profile written is
the one that was checked with that look. So two readings that disagree never make a third place up, and a failed one never
proves a change: with anything unread it waits (`context_unknown`).

## Texts (same places as today)

| Where | Text |
|---|---|
| The game's state, its own limit in Power Control | "This game already has its own power limit in Panel de Control: I leave it alone." |
| A limit in the game's own Steam profile that SweetSpot found there (it may be off) | "This game's own profile in Steam has a power limit that I didn't set: I leave it alone." |
| The same, and for Steam's slider | "I'd use {w} W: remove that one if you want me to set it." |
| Power Control suggests less | "Panel de Control thinks {w} W could be enough. It isn't checked, so I don't apply it." |
| Power row, "Optimal" | "your setting", when it's the player's (an existing text) |

## Proposed, not built

A button to hand that limit over to SweetSpot, for the games from before. It needs its screen drawn and approved first.

## Not in this block

Moving sessions and storage out of `main.py`, and splitting the panel: apart, so they aren't mixed with a change of what's
recommended.
