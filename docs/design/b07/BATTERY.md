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
right figures, over the whole session: its target and its other watts have to be of the same stretch of time. By the drop of its energy, by
its own draw read all along, or by both, that have to agree, also when the energy hardly moved. If not, it says why.

Some batteries say their charge (Ah) and not their energy. `sensors.battery()` makes Wh of it, by the design's voltage or, without it, by
that of the moment, that falls as it empties: enough to add a fifth to a drain. Those Wh aren't taken, nor any of nobody knows where from:
only its own draw.

Less than 0.5 W isn't a console being played: it's left out before anything is worked out from it.

**One session told by several records**: they have to agree on its battery, its light, its refresh, the charger and whether it slept
(`battery_conflict`), whichever comes first. `identity.py` looks at all the rest and knows nothing of these. A copy that doesn't have them, or
has some, keeps quiet and isn't against it. The one that says more of its battery is looked at, as it is: they aren't put together.

## Comparing (`compare`)

Two sessions of each side at least, each counted once. **Everything has to be the same but the one thing that's told to be another** (the limit
or the graphics): as `evidence.same_config`, and besides, the place the player said, the screen's light and its refresh, held still in each
session. Less than the noise is no difference. Draining less by not holding the target is told (`held`), and it's no saving.

**On a console nobody knows** only this installation's sessions count (`mark`, [IDENTITY](../b06/IDENTITY.md)): another one has another battery. The rest are `another_install`, once they've
been looked at to tell which are one session and whether they agree. For `lasts` too, and it isn't played now as another's session was.

## Hours (`lasts`)

**Always an estimate, and it says so**: the energy there is, or what it holds when full, over what was measured in two sessions at least
played as now. With from and to. What's left is only told while it's discharging. If they weren't played as now, or don't agree, there's
none. The light has to be the same (2 %) among all of them and now's, as when comparing.

## What's missing today

| Needed in each session | Today |
|---|---|
| `now_wh`, `full_wh` and the battery's state, at the start and at the end | read (`_battery()`), but only the percentage at the start (`bat0`) and what it lost, rounded (`bat`), get into the session |
| Whether the Wh come from the battery or were worked out from its charge | **not told** by `sensors.battery()` |
| The mean of `power_w`, how many readings and how long they cover | read every 5 s, and added up by game and preset (`_power_log`): all sessions together, with no context |
| Plugged in at any moment, and suspended | known while it's played (`plugged_any`; `_slept`, if it was over a minute). They decide whether `bat` is noted, and which metrics have answered. The session itself only says the charger changed (`varied`) or couldn't be read (`lost`) |
| The screen's light, lowest and highest | **not read** |
| The screen's refresh, lowest and highest | **not noted** in the session |
| The place | only if the player names it (`trial.scene`) |

So of today's sessions it only says `old_record` (a rounded share, of nobody knows how much, with nobody knows what light) or `no_battery`,
if they weren't played unplugged all along. They can't be made up for afterwards.

The hours the panel shows now come from `_power_log`: the whole console's drain, but with every light, place, limit and target of that preset
in one mean. The panel says so next to them (`src/battery.ts`): an estimate for a full charge, the mean draw it's from and for how long, and that
it's neither what's left nor a time that's been checked. If either figure is missing there are no hours. Its place and texts are provisional.

Not controlled, nor noted: variable refresh, volume, Wi-Fi and downloads, what's plugged into its ports, and how hot or how worn the
battery is. The hours don't keep back what it has left when it turns itself off.

## Hypotheses, for block 09

10 minutes, 80 % of the session at least, half a Wh, 20 readings over 80 % of that, 15 % between both ways of measuring, 2 % of light, and 0.5 W or 5 % of noise.
