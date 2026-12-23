# Block 07, point 3 · What the console drains, and how long it'd last

**Status: a pure module, `py_modules/advisor/drain.py`. Nothing calls it, it reads no sensor and writes nothing.** Made-up sessions only.

## Four things that aren't each other

| | Unit | Where from | Never |
|---|---|---|---|
| Energy there is now | Wh | `sensors.battery()["now_wh"]` | the percentage, nor a share of the full one |
| What it holds when full | Wh | `["full_wh"]`, as it's today | `design_wh`, the factory's |
| What the whole console drains | W | the drop of `now_wh` in a session, or the mean of the battery's own draw (`power_w`) | the APU's watts, nor the limit |
| What the APU draws | W | `sensors.apu_watts()`, the session's `w` | a drain: it's told next to it |

The power limit is none of them: it's what the APU is allowed. The APU's watts have one say: a drain clearly under them is wrong
(`below_the_apu`). They never say how much it is.

## A session's drain (`drained`)

**Measured**, from its battery alone: unplugged from start to end, discharging at both ends, never suspended, 10 minutes at least, and with
right figures. By the drop of its energy, by its own draw read all along, or by both, that have to agree. If not, it says why.

## Comparing (`compare`)

Two sessions of each side at least, each counted once. **Everything has to be the same but the one thing that's told to be another** (the limit
or the graphics): as `evidence.same_config`, and besides, the place the player said, the screen's light and its refresh, held still in each
session. Less than the noise is no difference. Draining less by not holding the target is told (`held`), and it's no saving.

## Hours (`lasts`)

**Always an estimate, and it says so**: the energy there is, or what it holds when full, over what was measured in two sessions at least
played as now. With from and to. What's left is only told while it's discharging. If they weren't played as now, or don't agree, there's
none.

## What's missing today

| Needed in each session | Today |
|---|---|
| `now_wh`, `full_wh` and the battery's state, at the start and at the end | read (`_battery()`), but only the percentage at the start (`bat0`) and what it lost, rounded (`bat`), get into the session |
| The mean of `power_w`, how many readings and how long they cover | read every 5 s, and added up by game and preset (`_power_log`): all sessions together, with no context |
| Plugged in at any moment, and suspended | known while it's played (`plugged_any`, `_slept`): they only decide whether `bat` is noted |
| The screen's light, lowest and highest | **not read** |
| The screen's refresh, lowest and highest | **not noted** in the session |
| The place | only if the player names it (`trial.scene`) |

So of today's sessions it only says `old_record`: a rounded share, of nobody knows how much, with nobody knows what light. They can't be made
up for afterwards.

The hours the panel shows now come from `_power_log`: the whole console's drain, but with every light, place, limit and target of that preset
in one mean. They stay as they are.

Not controlled, nor noted: variable refresh, volume, Wi-Fi and downloads, what's plugged into its ports, and how hot or how worn the
battery is. The hours don't keep back what it has left when it turns itself off.

## Hypotheses, for block 09

10 minutes, half a Wh, 20 readings over 80 % of the session, 15 % between both ways of measuring, 2 % of light, and 0.5 W or 5 % of noise.
