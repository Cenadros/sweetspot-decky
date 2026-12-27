# Block 06 · The game is updated, and put back

**Status: decided, and in place** (`gains.propose`, that nothing of the plugin calls yet; and `_learn_from`). Notes stay off. `tests/test_build_back.py`, on made-up games, build 1 → 2 → 1, shows each fault as it was, in memory, next to what's done now.

The plan's exit for this block asks for the next recommendation to put reflections first where they gave something, to keep the player's own values, and **to forget that preference in another build until it's confirmed again**.

## What happens

| | Updated, not played | A session in 2 | Back in 1 |
|---|---|---|---|
| Whose a learned value is | known | known | known |
| It's recommended, and Optimize writes it | yes | yes | yes |
| Votes | build 1's | start over, also with a session that casts none: one of each build decides nothing | start over again; they go on only if no session of 2 was learned from at all |
| "Settled" | still said | gone | has to be seen again |
| The player's own values | kept, and written | the same | the same |
| "Lowering the graphics didn't help", for learning (`cpu_limited`) | kept | forgotten | has to be seen again |
| The same, for the player (`note`) | still told | gone (it was still told, with the figures of 1) | has to be seen again |
| "Lowering the graphics helps" (`checked`) | kept | forgotten (it was kept) | has to be seen again |
| Reflections before shadows (`gains.py`) | the usual order (it was by what they gave in 1) | the usual order, till they're concluded in 2 | by what's concluded in 1 if nothing was in 2; else, the usual order |

Knowing whose a value is says nothing of whether it holds in this build. That the values themselves stay is on purpose (`_learn_from` says so): they're in place, and they're the way back.

`raised`, `lowered` and `spent` are kept, on purpose too: two bad sessions in 2 undo what was spent in 1. `floor`, `no_raise`, `unspent` and a check under way are forgotten. Not looked at here: the estimates for another screen or target, taken from entries of any build, and the measured power, that adds
up all of them.

## Three that went by another build

1. **`gains.propose` ordered by what a setting gave in the build before**, and put behind what gave nothing there; also with something else concluded in the new one. Now it's told ("gave_before") when that setting is the one that comes, and it doesn't choose.
2. **`checked` wasn't among what's forgotten.** In a new build the next step was taken for good with what was seen in the old one. Now its first step down is checked again: two sessions for each build in which something is lowered.
3. **`note` wasn't either.** After a first bad session in 2, the panel still told the check that was made in 1. Now it goes, and it's told again if the same is seen in 2, with its own figures. Till that first session it's in the entry, and the panel is who has to leave it out ([#147](https://github.com/Cenadros/sweetspot-decky/pull/147)).

## Decided (provisional, under delegated supervision)

- **The plan's exit comes before the design there was.** In another build what was seen before doesn't break a tie, downwards nor upwards, nor once something else has been concluded there.
- **Learned values stay as where to start from.** That they're recommended and written says nothing of having been verified in this build, and nothing may say so (what the panel's words say of it hasn't been looked at). Limits, targets and the player's own settings aren't moved because the build changed.
- **Back in 1 with nothing concluded in 2**, what was seen in 1 counts, if the whole context is the same: it's the same build. On another screen, resolution, limit, target, priority, charger, console or frame generation it doesn't.

What was known of 1 is gone once something's concluded in 2: only the build before is kept, to be told.

## Seen on the way, and not of this

A step down is being checked and the player sets that very setting: it's never written, and the two sessions that follow are still taken as played with it. It ends as "lowering the graphics didn't help", that stops any other step down in that build; or as "it helps", if the FPS go up for any other reason. It's looked at apart.
