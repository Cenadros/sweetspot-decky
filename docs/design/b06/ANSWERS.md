# Block 06 · Telling today's learning what a test answered

**Status: a proposal, tried on a bench (`tests/test_answers_learning.py`). Nothing of it is in the plugin, connected nor kept.** Made-up games, with the plugin's own learning at work. It goes on from [PENDING](PENDING.md).

The shadows were tried, it's known for sure that they give nothing, and the player went back. Two sessions later today's learning, that knows nothing of it, recommends the very same step.

## Four ways, side by side

| | Two sessions later | What it costs |
|---|---|---|
| As it is | the shadows again | the player answers the same thing for ever |
| Noted as its own check does (`cpu_limited`) | nothing | the reflections, that do give something, aren't recommended either |
| Told by the step alone, whatever the rest of the graphics are | the reflections | the shadows never come back in that version, though they were only tried with one set of the others |
| **Told by the step and by what it was tried from** | the reflections | with other graphics the shadows may be recommended again, but behind the rest |

## Proposed

**An answer is about one question, and only holds back that one.** The question is all of this, and with any of it another, it says nothing:

| | |
|---|---|
| How it was played | goal, target, limit, screen, resolution, charger… (`gains.key_of`) |
| The game's version | the build |
| From where | the print of all the graphics it was tried from |
| What moved | the setting, and all that go with it: neither one of them alone nor with another |
| How | down or up, from which value to which |

1. **Only what's known for sure**, to give nothing or to do harm: down, "same" or "worse"; up, "worse", or that it held its target less than before. A hint, a test that was left, or one that another build ended tells nothing. Nor does "unclear".
2. **It goes in by the door there is.** Learning already gives `learn.decide` which steps each setting may take (`moves`): that one is taken out, and it goes on to the next setting, or to the watts it'd come to with room to spare.
3. **The same step, from other graphics**, isn't ruled out, for nobody asked there. It goes behind the rest: it's recommended when there's nothing else.
4. **Falling short, and with all that could go down answered**, it's said once that the cause isn't known. Neither more watts nor "it can't" come out of it.
5. **The last answer counts.** The player asks for the same one again and now it gives something: the earlier one is gone. A hint doesn't take it away.

It never holds back:
- what the player asks for, or sets by hand;
- undoing, be it a raise that doesn't hold or a step that its own check found useless. It isn't a new try, and `decide` does it first;
- what's waiting. The answer to one setting leaves another's step, with its check, as it was;
- a useful one the player went back from. That they didn't want it isn't a result: see below.

## Case by case

| | |
|---|---|
| Two sessions later, all as it was | the next setting |
| A raise that did harm | what else there's room for: here, fewer watts |
| Another limit, or another build | recommended as always. Back where it was tried, it's known still |
| From 3 to 2 it gave nothing | from 2 to 1 is another question |
| Down it gave nothing | up is another question |
| Another setting that's useful, kept | it goes on with that one |
| Another changed by hand | other graphics: behind the rest |
| Two that go together | the two aren't recommended together. If each goes by itself by now, it wasn't asked; nor of the two, if it was asked of one |

## To be decided, or missing

- **Where it's kept.** Here it's only in the bench's memory. It'd have to be written along with taking back what was waiting, in one go. If only the second were written, the step comes back, as today; if only the first, it'd wait with its answer known.
- **Two steps at once.** Very short of FPS, learning goes down two. With one known to give nothing, the two aren't recommended either, though nobody tried them. The player may ask for one, not for two.
- **A useful one the player went back from** is recommended again. `choose` knows by its log; learning doesn't.
- **Coming back behind the rest** means that the same step may be asked again each time the graphics change, once there's nothing else.
- **An answer has no end** but another build, or the same question answered otherwise.
- **Estimates** from another way of playing (`_tune_inherit`) don't ask for answers. They weren't tried.
- What the player is told when a step isn't recommended because it was answered: it needs its design, and the owner's validation.
- Only `ini` files were tried, on a console that's known.
