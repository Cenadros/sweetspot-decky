# Block 06 · A step is judged only if it was in the game's file

**Status: tried on the bench (`tests/test_step_applied.py`), and a proposal. Nothing of the plugin changes with it**, and notes stay off. Made-up games.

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

## What's proposed

In `_learn_from`, worked out before the entry's turn is taken, with the profile the candidates come from, read again to know that it was the same:

1. **A step that isn't there whole, nor will be, is let go**, with no conclusion and nothing told: the player has their own on one of its settings, or on its second place; the game writes one of them itself, or the second place; or the file was, as it was played, what Optimize writes, and that isn't the step's value.
2. **Such a setting isn't a candidate**, while it's known to be so. If not, it'd be lowered again and let go again, down to its lowest with nobody looking. Learning goes on with the others, and their first step is checked.
3. **Else it has to be shown that it was there**: the file's settings can be read and are what Optimize writes, and the session's fingerprint is that same one at its start and, if it was noted, at its end. If it can't be told this time (the charger put in at the close, where something else was learned; a profile that can't be read just then), the session isn't counted, and the check waits for another. A session whose graphics changed while it was played doesn't get here today either: what this adds is what changes after the close.

The player's own values, the limits and the targets aren't touched by any of it. It shows that the step was in the file, and not that the game went by it.

With it put in, on copies apart, two tests of the ones there are would change, for they ask for what's called a fault here: `a_step_that_didnt_help` (`test_decision.py`), where the player has 0 on the very setting that's checked and it's undone as not helping; and `a_companion_that_didnt_move` (`test_support_real.py`), where theirs is on the one that goes along. What comes after that point in each hasn't been seen with it. The rest of those two files passes, and so do `test_learn`, `test_evidence`, `test_regression`, `test_support`, `test_noted`, `test_origin`, `test_device`, `test_notes_back`, `test_tune_plain`, `test_session_offer`, `test_trial`, `test_proposals`, `test_close_kept`, `test_clean_install`, `test_transition` and `test_tune_turns`. The others haven't been run with it.

## To be decided

- What was learned for a setting that's the player's stays in the entry, under theirs. If they take theirs off, it's recommended with nobody having checked it.
- **A step up has part of this too**, by reading, and it isn't tried: with the player's own on it, it's taken as in place and noted as raised without having been written. Undoing it leaves that setting alone while it's theirs. With this, one the game writes couldn't be undone either.
- **A game that writes only one of a setting's places** leaves the whole setting out, for as long as it's noted that it does, though the other place may be the one that works. How often that happens isn't known.
- **When it can't be told**, and with no check under way, the candidates are today's: a setting learned and not written may go down another step. It takes something passing at each of those decisions.
- **"Can't reach its target"** may be said with a setting left out for being the game's, and not at its lowest. It already happens with the player's own.
- If it's taken, `dropped: "held"` is a new answer for [DECISION.md](DECISION.md).
