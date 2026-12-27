# Block 06 · The game is updated, and put back

**Status: tried on the bench (`tests/test_build_back.py`), and a proposal. Nothing of the plugin changes with it**, and notes stay off. Made-up games: build 1 → 2 → 1.

The plan's exit for this block asks for the next recommendation to put reflections first where they gave something, to keep the player's own values, and **to forget that preference in another build until it's confirmed again**.

## What happens today

| | Updated, not played | A session in 2 | Back in 1 |
|---|---|---|---|
| Whose a learned value is | known | known | known |
| It's recommended, and Optimize writes it | yes | yes | yes |
| Votes | build 1's | start over, also with a session that casts none: one of each build decides nothing | start over again; they go on only if no session of 2 was learned from at all |
| "Settled" | still said | gone | has to be seen again |
| The player's own values | kept, and written | the same | the same |
| "Lowering the graphics didn't help", for learning (`cpu_limited`) | kept | forgotten | has to be seen again |
| **The same, for the player** (`note`) | still told | **still told, with the figures of 1** | the same, till a session reaches its target or something else is decided |
| **"Lowering the graphics helps"** (`checked`) | kept | **kept** | **kept** |
| **Reflections before shadows** (`gains.py`, that nobody calls) | **by what they gave in 1** | **the same, till that very setting is concluded in 2**: another one's conclusion doesn't end it | by what's concluded in 1 if nothing was in 2; else, 2 is the build before |

Knowing whose a value is says nothing of whether it holds in this build. That the values themselves stay is on purpose (`_learn_from` says so): they're in place, and they're the way back.

`raised`, `lowered` and `spent` are kept, on purpose too: two bad sessions in 2 undo what was spent in 1. `floor`, `no_raise`, `unspent` and a check under way are forgotten. Not looked at here: the estimates for another screen or target, taken from entries of any build, and the measured power, that adds
up all of them.

## Three that go by another build

1. **`gains.propose` orders by what a setting gave in the build before.** It says so ("gave_before"), but it goes first, with nothing seen in this one. What gave nothing there goes behind, too. The [README](README.md#whats-remembered-conclude) chose it: "only worth seeing first, and it's told as that". The plan's exit asks for the opposite.
2. **`checked` isn't among what's forgotten.** The first step down of a game is checked with two sessions. Once one helped, no other is for that priority, target, screen and charger, in any build. In a new one the next step is taken for good with what was seen in the old one. The plan doesn't name this one: [USER_JOURNEY](../../USER_JOURNEY.md) says that the first step down is checked, and that an update starts that place's learning over.
3. **`note` isn't either.** After a first bad session in 2, the panel still tells the check that was made in 1.

## What's proposed

1. In `gains.propose`, the order without the build before: `(*w, -i if …)`, with no `old`. "gave_before" goes on being told when that setting is the one that comes. Three tests of `test_gains.py` say today's order and would change, and that sentence of the README: `another_version_of_the_game_forgets_till_it_is_seen_again`, `a_shortcut_forgets_too` and `a_hint_doesnt_change_what_is_known`.
2. In `_learn_from`, `checked` and `note` among what another build forgets. What's told as forgotten (`forgot`), DECISION.md and ORIGIN.md have to say so. The player would be told again if the same is seen in 2, with its own figures.

With both put in, on copies apart, only those three tests of `test_gains.py` change. These pass as they are: `test_experiment`, `test_learn`, `test_decision`, `test_support`, `test_support_real`, `test_origin`, `test_device`, `test_noted`, `test_tune_plain`, `test_notes_back`, `test_watching`, `test_proposals`, `test_evidence`, `test_regression` and `test_transition`. The rest haven't been run with them.

They're tried in memory by the test, next to today's: in 2 the usual order comes back, a weak try confirms nothing, a strong one puts reflections first again, and a step down that doesn't help there is undone.

Forgetting `checked` costs two sessions of looking for each build in which it lowers something.

## Decided (provisional, under delegated supervision)

- **The plan's exit comes before the design there was.** In another build what was seen before doesn't break a tie, downwards nor upwards, nor once something else has been concluded there.
- **Learned values stay as where to start from.** That they're recommended and written says nothing of having been verified in this build, and nothing may say so (what the panel's words say of it hasn't been looked at). Limits, targets and the player's own settings aren't moved because the build changed.
- **Back in 1 with nothing concluded in 2**, what was seen in 1 counts, if the whole context is the same: it's the same build. On another screen, resolution, limit, target, priority, charger, console or frame generation it doesn't.

What was known of 1 is gone once something's concluded in 2: only the build before is kept, to be told.

## Seen on the way, and not of this

A step down is being checked and the player sets that very setting: it's never written, and the two sessions that follow are still taken as played with it. It ends as "lowering the graphics didn't help", that stops any other step down in that build; or as "it helps", if the FPS go up for any other reason. It's looked at apart.
