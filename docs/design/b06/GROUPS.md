# Settings that go together, and a step of them

**Status: in the plugin** (`main.py`, `_as_a_whole` and the check in `_learn_from`; `learn.decide`). Provisional design decisions, taken under delegated supervision. Tried on made-up games (`tests/test_group_step.py`, `tests/test_step_applied.py`), next to the fault as it was; not on a console.

## What was wrong

One step wrote the same value in all of them, from the first one's, and going back wrote the first one's earlier value in all. Up to what the last Optimize left in the game's file:

| Shadows, reflections | Lowered to | Undone to | Now |
|---|---|---|---|
| 3, 3 | 2, 2 | 3, 3 | the same |
| 3, 2 | 2, 2 | **3, 3** | not moved |
| 3, 1 | **2, 2** (one goes up) | **3, 3** | not moved |
| 2, 3 | 1, 1 | **2, 2** | not moved |

## What's done

- They move only if all have the same value now (what Optimize writes or, if it doesn't write one, what the file has), the step takes them all to the same one, none is the player's nor set by the game itself, and Optimize can write them all. So there's one earlier value, and it's true.
- A check keeps the fingerprint of all that Optimize writes but the step. It's judged only if that's the same, the step is what's written, and the session was played with that very file. Something else changed: it's let go (`dropped: "changed"`), with nothing concluded; the step stays. If it can't be told this time, the session isn't counted.
- What was learned and Optimize doesn't write isn't asked for again, nor taken as nothing left to lower.
- Leaving some out doesn't raise the power, nor says that the target can't be reached, while any of those that aren't the player's could still go down. That's so too when it's left out because one of them is at a value that isn't on its scale, can't be written, or would bring frame generation, whichever it is; one at a value nobody knows isn't touched. One that isn't in the file, or whose scale nobody knows, is no part of what goes together there: the other goes by itself. Unreal's second place doesn't count as something that could go down: it only goes with its group.

## What stays as it was

- A session that used the whole power limit still asks for more: it's what was short, and not the group left out.
- A step up noted before this goes back as it did.
- A check an earlier version left under way: of some that go together, it's let go, for it doesn't say what each one had; of only one, it's looked at as then. What that version already made even stays even: what each one had isn't known any more.
- **A setting by itself that Optimize doesn't write** and is at another value than the reference's: not touched here. One that the game writes takes no step since, and leaving it out counts as leaving a group out, unless its file has it at its lowest ([APPLIED](APPLIED.md#a-step-down-that-optimize-doesnt-write)). That goes for a group as well: whether what the game writes could go down is told by the file, and not by what Optimize would write.
- `watching.py`, not connected, goes by the same rule (`together`, and `observed.left_apart` for what's left out before that), Unreal's second place included, and its own tests leave out what the game writes ([WATCHING](WATCHING.md#what-the-game-writes-by-itself)). It goes by what the file has, and the plugin by what Optimize writes: of one that the game writes itself it's told what Optimize would (`writes`), but where Optimize doesn't write one that's by itself, they may differ. What it isn't told, and so may say otherwise too: a setting that was learned and Optimize doesn't write; in which of two files the game sets a key; and which priority a second place is written for.
- `proposals.py`, not connected either, goes by it in all it offers of the graphics, today's learning and its own tests: some that go together are moved as one from the same value, or not at all, and that's told (`passed`, `group_split`). What goes by itself is offered all the same. One said in two rows goes by all that any of them names. What was raised before goes back as in the plugin, leaving the player's where it is, and here what the game writes too, also with theirs on the first one: then it has to be told what they were raised to (`observed.rest_up`, the game's `rest`), for the file alone doesn't say it, and without that nothing's proposed. A setting by itself that the game writes is neither raised nor lowered, as in the plugin (`the_games`), by itself nor by being asked, nor is one whose companion is the game's, in the file or not ([what it does with them](../proposals/README.md#what-the-game-writes-by-itself)). And nothing goes back if one that isn't theirs is at another value by now, that the plugin would write over.

## Alternatives, not taken: they change the policy on power

1. **All of the group is the player's** (or its first place in Unreal, that keeps it twice: the second only goes with it): more power is still proposed, as with any setting of theirs. It could be held too; then nothing would be proposed to who sets all their graphics, though the watts are the only thing left to move.
2. **Held for good.** With an uneven group and nothing else to lower (or an even one of which one setting's step would bring frame generation), nothing is proposed, and the panel doesn't say why. It could offer the power as a choice, saying that some graphics were left out. That's new words in the panel: to be validated first.
3. **Room to spare.** A group that's uneven, or whose settings wouldn't go up alike, isn't raised either, and with no other to raise, Balanced and Image go on to lower the watts, as with everything at its best. It could be held the same way; it'd cost battery.
4. **Lower each from its own** (3, 1 → 2, 0), keeping what each one had. It'd need an earlier value for each in the check, and in what reads it (`support.py`, `transition.py`); and in the menu they're one option, that may not be able to say that.
