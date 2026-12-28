# Block 06 · A step is judged only if it was in the game's file

**Status: what this trial found is mended in the plugin by [GROUPS.md](GROUPS.md), but for a setting by itself that the game writes.** What follows is the trial as it was made, with "today" as the plugin was then, and the proposal as it was tried: its code and its results are those of commit f9d6b38, and can't be run from here. `tests/test_step_applied.py` goes on showing each fault as it was, in memory, next to what the plugin does now. Notes stay off. Made-up games.

What was done differently from the proposal: what's kept to judge by is the fingerprint of all that Optimize writes but the step (it mends the two divergences under "What it doesn't mend"); leaving some that go together out no longer asks for more power; and what's let go is said as `dropped: "changed"`.

## What happens today

The first graphics step down is checked with the two sessions that follow ([USER_JOURNEY](../../USER_JOURNEY.md)). `_check_session` looks at the target, the power limit and the FPS, and not at whether the step was in the game's file. The session does say that the file had what
Optimize writes (`at_goal`), and that includes the player's own values: with one on that very setting, the step is never written and everything looks right.

| The step was 3 → 2, and | In the file | Two bad sessions | Two good ones |
|---|---|---|---|
| nothing else | 2 | it didn't help | it helps |
| the player sets 3 before it's applied | 3 | **it didn't help** | **it helps** |
| the player sets 3 after the first one | 2, then 3 | **it didn't help**, by both | |
| the player sets 2 | 2 | it didn't help, and it's taken back from under a value that's theirs | |
| the game writes that setting itself | not known | **it didn't help** | |

"It didn't help" tells the player so and stops any other step down; "it helps" lets the next ones go unchecked. Both are false if it wasn't there. The same happens with the player's own on a setting that moves with it, or on its second place in Unreal: the step is there by half.

**That the last value is right doesn't say that the step was made.** Two settings that go together, the step is 3 → 2, and what the file had in the sessions it's asked from and in the ones it's judged by:

| The second one | First | Second | Today | Proposed |
|---|---|---|---|---|
| the player's, at 1, since before | 3 → 2 | 1 → 1 | judged | not lowered |
| the player's, at 2, since before | 3 → 2 | **2 → 2** | judged, and `support.py` credits it | not lowered |
| nobody's, and at 2 already | 3 → 2 | **2 → 2** | judged, and credited | **judged** |
| nobody's, and at 1 already | 3 → 2 | **1 → 2: it goes up** | judged, and credited | **judged** |

Undoing it puts 3 in the entry for both, and the second one never had it. If it's the player's, the file keeps theirs; if it's nobody's, Optimize would write that 3.

## What's proposed

In `_learn_from`, worked out before the entry's turn is taken, with the profile the candidates come from, read again to know that it was the same:

1. **A step that isn't there whole, nor will be, is let go**, with no conclusion and nothing told: the player has their own on one of its settings, or on its second place; the game writes one of them itself, or the second place; or the file was, as it was played, what Optimize writes, and that isn't the step's value.
2. **Such a setting isn't a candidate**, while it's known to be so. If not, it'd be lowered again and let go again, down to its lowest with nobody looking. Learning goes on with the others, and their first step is checked.
3. **Else it has to be shown that it was there**: the file's settings can be read and are what Optimize writes, and the session's fingerprint is that same one at its start and, if it was noted, at its end. If it can't be told this time (the charger put in at the close, where something else was learned; a profile that can't be read just then), the session isn't counted, and the check waits for another. A session whose graphics changed while it was played doesn't get here today either: what this adds is what changes after the close.

The player's own values, the limits and the targets aren't touched by any of it. It shows that the step was in the file, and not that the game went by it.

With it put in, on copies apart, two tests of the ones there are would change, for they ask for what's called a fault here: `a_step_that_didnt_help` (`test_decision.py`), where the player has 0 on the very setting that's checked and it's undone as not helping; and `a_companion_that_didnt_move` (`test_support_real.py`), where theirs is on the one that goes along. Run whole, on copies, with each comparison noted and none stopping it: in the first, what comes after is the same as today; in the second, theirs is on R since before the step, at 1 and at 2, and in both the group isn't lowered: more power is proposed, that is what's proposed today with nothing left to lower. The rest of those two files passes, and so do `test_learn`, `test_evidence`, `test_regression`, `test_support`, `test_noted`, `test_origin`, `test_device`, `test_notes_back`, `test_tune_plain`, `test_session_offer`, `test_trial`, `test_proposals`, `test_close_kept`, `test_clean_install`, `test_transition` and `test_tune_turns`. The others haven't been run with it.

## What it doesn't mend

Two divergences seen on the bench, the same today and with the proposal. It looks at what there is as it's judged, and not at what there was in the sessions the step was asked from:

1. **The group that doesn't move whole with nothing of the player's in it**, the last two rows above. `support.py` doesn't tell it either: it asks where each one ended, and that the first one moved.
2. **Another setting changes meanwhile.** The step is there whole, and the player changes another one before its first session, between the two, or only for the first. It's concluded all the same, that it helps or that it doesn't, and what's compared isn't the step alone. `support.py` does tell it (`together`), and nothing in the plugin calls it yet.

To mend both, the check would have to keep what each setting had in the sessions it was asked from, and judge only if the whole group moved, and nothing else did. A group that didn't would have to be let go, for it'd wait for good; and something be done with it as a candidate, or it'd be lowered again with nobody looking. It isn't tried.

## To be decided

- **Graphics against watts.** With the player's own on one of a group, that group isn't lowered; with nothing else left to lower, more power is proposed (15 → 17 W on the bench), where today the other half goes down first.
- **Two readings that fail alike**, with a good one between them, still let a check go; so does the charger in, out and in within them. It'd be worked out in one single look before it goes into the plugin.
- What was learned for a setting that's the player's stays in the entry, under theirs. If they take theirs off, it's recommended with nobody having checked it.
- **A step up has part of this too**: tried since, and mended in the plugin ([below](#a-step-up)).
- **A game that writes only one of a setting's places** leaves the whole setting out, for as long as it's noted that it does, though the other place may be the one that works. How often that happens isn't known.
- **When it can't be told**, and with no check under way, the candidates are today's: a setting learned and not written may go down another step. It takes something passing at each of those decisions.
- **"Can't reach its target"** may be said with a setting left out for being the game's, and not at its lowest. It already happens with the player's own.
- If it's taken, `dropped: "held"` is a new answer for [DECISION.md](DECISION.md).

## A step up

**Status: in the plugin** (`_learn_from`; `tests/test_raise_applied.py`, next to each fault as it was). Provisional design decisions, taken under delegated supervision. Made-up games, not a console.

With room to spare a setting is raised; if it no longer holds, the last one raised goes back. Tried with the player's own, or the game's, put in after it's recommended and before Optimize, or later:

| Raised, and then | In the file | It falls short, twice | Now |
|---|---|---|---|
| nothing else | the step | it goes back | the same |
| the player sets it, only one raised | theirs | nothing's said of it; theirs stays | the same |
| the player sets it as it was, before it's applied | as it was | the first one takes the offer back | the same |
| two raised, and the last is the player's | the first one's step, and theirs | **the first isn't taken back: it's lowered as if it were new, said not to help, and left raised for good** | the first goes back |
| two that go together, and the first is the player's | theirs, and the other one's step | **the other one stays raised**, and another setting is lowered | the other one goes back |
| two that go together, and the second is the player's | the first one's step, and theirs | the first goes back | the same |
| two raised, and the game takes the last over | both, and Optimize doesn't write the last any more | **the last one "goes back" first, and isn't written** | the first goes back first |
| the game writes it since before | as the game has it | noted as raised, **and never written** | not raised: the next one is |

- What goes back of a group whose first one is the player's is told as new in the panel, as any other change to be written.
- What's the player's by now stays noted as raised, and so do the rest: if they take theirs off, it's written, and it can go back.
- `learn.decide` is as it was, and so is its rule for the power. Falling short, the watts still come only once what was raised is back and nothing's left to lower. With the last raise the game's, that's after the same sessions as before. With it the player's, **more power is now proposed where before it wasn't** (15 → 17 W on the bench, once the first one is back and it's still short): it's what the same rule says with nothing of theirs, and what stopped it was the false word on the first setting. And if those sessions used the whole power limit, the watts now come **two sessions later**: the first one goes back before. With room to spare, a setting that the game writes no longer takes a turn: with nothing else to raise, Balanced and Image go on to lower the watts, as with everything at its best, two sessions sooner than when that step was offered in vain.

`watching.py` and `observed.py`, not connected, choose the way back as the plugin does (`tests/test_watching_raise.py`), and don't say to raise what the game writes.

What isn't mended: with the player's own on the only one raised, and nothing left to lower, more power is still proposed, as before. One the game took over after it was raised, with no other raise left, is still said to go back though Optimize doesn't write it.

## A step down that Optimize doesn't write

**Not mended in the plugin: what follows is a proposal, for a review of its own.** Shadows at 3, by itself, and short sessions with the GPU busy (`tests/test_transition.py`, on made-up games; "reflections" can go down from 2, or are at their lowest):

| whose shadows are | in the file | what's learned | what comes next, today |
|---|---|---|---|
| nobody's | 2, then 3 again | lowering them didn't help, and it's so | it says so, and proposes nothing else |
| **the game's, since before** | **3 all along** | **they didn't help: of a step that never was** | **the same: no reflections, no watts** |
| **the game's, once the step is written** | what the game puts (2, as tried) | they didn't help, and going back isn't written | the same |
| the player's, since before | 3 all along | nothing of them | reflections are lowered and checked. At their lowest, 15 → 17 W |
| **the player's since, with a check of an earlier version** | what they set | **they didn't help**, though it may not have been played | no reflections, no watts. With reflections at their lowest, the watts, two sessions later than with a check of today |

If it reaches its target instead, or gains 6 %, it's noted that the graphics do limit it (`checked`), of the same step that never was. From then on shadows go on being "lowered" with no check, 1 and then 0, with 3 in the file, and nothing else is proposed meanwhile.

**To mend it, three things in `_learn_from`**, tried only in memory in that same test:

- A row by itself that the game writes takes no step, neither up nor down (`moves`).
- A check of one by itself is let go too if the game writes it (`alone` only asks that of more than one).
- And so is one of an earlier version, of one by itself, if it's the player's or the game's by now.

With the three, reflections are lowered in all of those, and at their lowest the watts are proposed (15 → 17 W); nobody's stays as it is. With only the first, a check that's under way still ends in that false word.

- **It moves the power**: more watts would be proposed where now nothing is. And with the watts at their most and nothing else to lower, it'd say that it can't reach it and offer the lower FPS, where now it says that the cause isn't known. It's what's done with one that's the player's, and it needs its own look.
- **A key that's in two files, and the game writes only one**, counts as the game's: today it goes down, and Optimize does write the other file. It'd take no step, as it takes none up. That's from reading, not tried.
- **What's learned already in that way stays**: nothing tells it from a check that was right. "It didn't help" and `checked` go with the game's next version; the value of the step stays learned.
