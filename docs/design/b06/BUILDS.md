# Block 06 · The game is updated, and put back

**Status: tried on the bench (`tests/test_build_back.py`), and a proposal. Nothing of the plugin changes with it**, and notes stay off. Made-up games: build 1 → 2 → 1.

The plan's exit for this block asks for the next recommendation to put reflections first where they gave something, to keep the player's own values, and **to forget that preference in another build until it's confirmed again**.

## What happens today

| | Updated, not played | A session in 2 | Back in 1 |
|---|---|---|---|
| Whose a learned value is | known | known | known |
| It's recommended, and Optimize writes it | yes | yes | yes |
| Votes | build 1's | start over: one of each build decides nothing | start over again; with no session in 2 that teaches, they go on |
| "Settled" | still said | gone | has to be seen again |
| The player's own values | kept, and written | the same | the same |
| "Lowering the graphics didn't help" | still said | forgotten | |
| **"Lowering the graphics helps"** (`checked`) | kept | **kept** | **kept** |
| **Reflections before shadows** (`gains.py`, that nobody calls) | | **by what they gave in 1** | by what they gave in 2, if something was concluded there |

Knowing whose a value is says nothing of whether it holds in this build. That the values themselves stay is on purpose (`_learn_from` says so): they're in place, and they're the way back.

## Two that go by another build

1. **`gains.propose` orders by what a setting gave in the build before.** It says so ("gave_before"), but it goes first, with nothing seen in this one. What gave nothing there goes behind, too.
2. **`checked` isn't among what's forgotten.** The first step down of a game is checked with two sessions. Once one helped, no other is, in any build. In a new one the next step is taken for good with what was seen in the old one.

## What's proposed

1. In `gains.propose`, the order without the build before: `(*w, -i if …)`, with no `old`. "gave_before" goes on being told when that setting is the one that comes. Three tests of `test_gains.py` say today's order and would change: `another_version_of_the_game_forgets_till_it_is_seen_again`, `a_shortcut_forgets_too` and `a_hint_doesnt_change_what_is_known`.
2. In `_learn_from`, `checked` among what another build forgets. `test_learn`, `test_decision`, `test_support` and `test_origin` pass with it; the rest haven't been run.

Both are tried in memory by the test, next to today's: in 2 the usual order comes back, a weak try confirms nothing, a strong one puts reflections first again, and a step down that doesn't help there is undone.

The second one costs two sessions of looking for each build in which it lowers something.

## To be decided

- **Learned values in a new build** go on being recommended and applied with nobody confirming them. The plan speaks of the preference, and not of them.
- **Back in 1 with nothing concluded in 2**, the notes of `gains.py` are 1's own: reflections go first at once. The game is the very same build, and nobody noted that it had changed. Asking to confirm it again would need noting which build was seen last.
- What was known of 1 is gone once something's concluded in 2 and then in 1: only the build before is kept.

## Seen on the way, and not of this

A step down is being checked and the player sets that very setting: it's never written, and the two sessions that follow are still taken as played with it. It ends as "lowering the graphics didn't help".
