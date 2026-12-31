# Block 06, step 3 · The screens of a graphics test

**Status: a design, with the provisional design decisions of Dec 23 in it: open to change, and not a final approval. Nothing here is built, and nothing is connected.** Static mock-ups with made-up games (Hollow Lands,
Night Watch, Nimbus Run, Lumen Drift), in the panel's Spanish; the longest ones in English too. They show what `experiment.py`, `gains.py`
and `identity.py`, in main and unconnected, already work out. [INTEGRATION.md](INTEGRATION.md) says how they'd be connected.

To the player it's **«una prueba»**: is it worth changing this one setting in this game? Never "experiment", "candidate" nor "reference".

`screens/build.py` draws them again, with a browser of its own and no network. Panel: 320 × 508, the Quick Access column in the smallest window
measured (854 × 508, on the ROG Ally X). Dialogs: that whole window, ending above Steam's bar.

## The way through

```mermaid
flowchart TD
  O[01 Offer] -->|Ahora no| N[Nothing changes, and it isn't offered again by itself] -->|asked for| L[30 This game's tests] --> A
  O -->|Aplicarlo sin comparar| D[29 Confirm: no test begins]
  O -->|Ver en qué consiste| A[03 · 04 Accept, with or without a place]
  A -->|with a place| B[05 Before: 2 sessions]
  A -->|without: the 2 it has count| R[07 Ready to apply]
  B --> Q[06 Was it there?] --> B
  B --> R -->|Aplicar| W[08 Waiting to close] --> C[09 After: 2 sessions, 3 at most]
  C -->|a session holds the target less| G[28 Notice: go on, or end it and go back]
  G -->|go on| C
  G -->|end it| K
  C --> Q2[06 Was it there?] --> C
  B <-->|another limit, screen, charger…| P[11 Paused]
  C <--> P
  C -->|same place in all of them| S[13 · 16 · 17 Confirmed, for or against]
  C -->|if not| H[14 Hint]
  C -->|14 days| T[15 Time is up, with a hint or none]
  B -->|14 days, an edit, an update, or ending it| Z[25 Ended, nothing was changed]
  W -->|it can't be written| F[27 Try again] --> W
  C -->|the player edits it| E[19 It's yours: nothing's offered]
  C -->|the game is updated| U[20]
  S --> X{Keep · Go back · Leave it myself}
  H --> X
  T --> X
  U --> X
  X -->|Volver| K[18 Confirm]
```

Terminar la prueba (21) is there in every step. 21 leads to `X` if the change was applied, and to 25
if it wasn't.

## Screens

| # | | When (`experiment.py`) | What it has to make plain |
|---|---|---|---|
| 01 | [Offer](screens/01-offer.png) · [en](screens/01-offer-en.png) | `state: offered` | why now, the one change, that it's optional |
| 02 | [Offer after a hint](screens/02-offer-after-a-hint.png) | offered, with `exp.hint` | "parecía"; it's there because it was asked for |
| 03 | [Accept](screens/03-accept.png) · [en](screens/03-accept-en.png) | before `accept()` | what the player has to do, what's not touched, the two ways |
| 04 | [With a place](screens/04-accept-with-a-place.png) · [en](screens/04-accept-with-a-place-en.png) | `accept(place=…)` | it starts from zero; it'll be asked each time |
| 05 | [Before the change](screens/05-before.png) | `accepted`, `sides[0]` short | what's next, how many, that nothing's been changed |
| 06 | [Was it there?](screens/06-was-it-there.png) | a session closed, with a place | which session, and three answers with none chosen |
| 07 | [Ready to apply](screens/07-ready-to-apply.png) · [en](screens/07-ready-to-apply-en.png) | `may_apply()` | only this is written, and only if it's pressed |
| 08 | [Waiting to close](screens/08-waiting-to-close.png) | asked for, not read back yet | not said to be on till it's been checked |
| 09 | [After the change](screens/09-after.png) · [en](screens/09-after-en.png) | `applied` | both sides next to each other, whether the target's held, and no conclusion yet. "1 de 3" without a place |
| 10 | [Sessions and reasons](screens/10-sessions-and-reasons.png) · [en](screens/10-sessions-and-reasons-en.png) | `sides`, `thrown` | which count, and why the others don't |
| 11 | [Paused](screens/11-paused.png) | `paused: [FIELDS]` | what's different, how to go on, that the time runs |
| 12 | [Power Control's limit not seen](screens/12-power-control-unseen.png) | `thrown: power_not_fixed` or `context_unknown`, with Power Control setting it | what to do; its limit isn't guessed |
| 13 | [Confirmed, it helps](screens/13-confirmed.png) · [en](screens/13-confirmed-en.png) | `end.result: better`, `after: keep` | stated, "aquí"; keep or go back; that the target's still out of reach, if it is |
| 14 | [Hint](screens/14-hint.png) · [en](screens/14-hint-en.png) | `end.hint` | "parece"; no "keep"; how to confirm it |
| 15 | [Time is up](screens/15-time-is-up.png) · [en](screens/15-time-is-up-en.png) | `end.why: idle` | nothing was changed by itself; what's still on |
| 16 | [Confirmed, no use](screens/16-not-worth-it.png) · [en](screens/16-not-worth-it-en.png) | `result: same` or `worse`, lowering | going back is first, and isn't done by itself |
| 17 | [More image, target lost](screens/17-more-image-target-lost.png) · [en](screens/17-more-image-target-lost-en.png) | raising, `held` isn't "met" | the target comes before the image |
| 18 | [Go back?](screens/18-go-back.png) | `outcome: back` | exactly what's written, and what isn't |
| 19 | [You changed it](screens/19-you-changed-it.png) | `end.why: edited` | it's theirs, and nothing's put over it |
| 20 | [The game was updated](screens/20-game-updated.png) | `end.why: another_version` | why it can't go on |
| 21 | [End the test?](screens/21-end-the-test.png) · [en](screens/21-end-the-test-en.png) | `stop()` | what's lost and what isn't |
| 22 | [The power waits](screens/22-power-waits.png) | block 07, with a test open | one question at a time |
| 23 | [It can't be read](screens/23-note-unreadable.png) | `end.why: damaged` | the way back isn't lost with the rest |
| 25 | [Ended, nothing changed](screens/25-ended-with-nothing-changed.png) | any end with `applied: false` | there's nothing to go back from |
| 26 | [Offer more image](screens/26-offer-more-image.png) · [en](screens/26-offer-more-image-en.png) | `exp.dir: up` | the target comes first |
| 27 | [Couldn't be written](screens/27-could-not-write.png) | the write failed, here or going back | how it was left, and what to do |
| 28 | [Worse during the test](screens/28-worse-during-the-test.png) · [en](screens/28-worse-during-the-test-en.png) | the last session with the change holds the target less than every one before, or its FPS or lows are under them by more than `gains.noise`. By its own figures only; how smooth it was before, by the sessions that say it, two at least | the way out now: `stop()`, then 18. Nothing's concluded |
| 29 | [Apply without comparing](screens/29-apply-without-comparing.png) · [en](screens/29-apply-without-comparing-en.png) | from 01 or 26; no test | what's written, that nothing will be known of it, and what Restore puts back |
| 30 | [This game's tests](screens/30-ask-for-it-again.png) · [en](screens/30-ask-for-it-again-en.png) | what was turned down, or ended as a hint | how to ask for it. Always the last card in Optimizar, if there's any; with a test going on it says "Cuando acabe la prueba en marcha", with no buttons |

[24](screens/24-hint-or-confirmed.png) isn't a screen: it's a reference of how a hint and a confirmed result are told apart.

19 is also what's shown if the player changes the value once it's over and before choosing (`outcome()` gives `left` and no offers).

## Rules

- **What's next comes in words**: "Qué toca", "Qué hacer", "Para seguir". Every screen has a way on or a way out.
- **One session never concludes.** The figures are shown from the first, next to "no concluyo nada".
- **Confirmed and hint look different without colour**: a solid border, a tick and a statement; a dashed one and "parece". A confirmed "no" is
  as sure as a "yes", and doesn't look like one: ▲ and "no ayuda" or "va peor", never the green tick.
- **Keep** is only for a confirmed gain, and makes it part of what's recommended. **Leave it myself** is any other, and makes it the player's:
  as any edit by hand, SweetSpot doesn't move it afterwards.
- **Nothing is written without a button that says what.** Going back asks once more; ending doesn't go back.
- **The player's edits win**: a key of the pair changed, or fixed at its same value, ends it, and neither going back nor keeping is offered.
- Going back is never told as done till it's been read back from the file, as applying it. If it can't be written, it says so, and that it's
  still as it was (`write_failed`, as the panel does today).
- **Whether the target is held is always said** while a test goes on and when it ends, also when the change helps ("Aún no llegas a 60").
- **The FPS are medians, and are called so**: each session's is the median of its readings, and each side's the median of its sessions
  (`gains.compare`). "FPS (mediana)", the word Medir has for one session; never "de media". The watts of a side are the median of its sessions'
  too. Medir and the panel's own "FPS de media" put several sessions together by time played, so they may differ from these: 10 says what these are.
- **APU draw is the APU's**, never the battery's nor the limit.
- The place is the player's text: shown between « », kept on this console, in no notice of the system nor diagnosis.

## When it ends: what's free, and what isn't

Two things that aren't the same, and were told as one:

| | |
|---|---|
| **The test** | ends, whatever the end, its time up included, and holds nothing back from then on (`holds_learning` is false). It doesn't wait for the player to choose |
| **The setting left undecided** | today's learning only takes sessions played with the priority's own graphics (`at_goal`, in `_learn_context`). With Medium in the file and High in the priority, those sessions are measured and kept in the history, and may teach nothing about other settings |

So the text is "Ya puedo proponerte otros cambios. Con Sombras aún sin decidir, quizá no aprenda de lo que juegues", and never "hasta que elijas
no aprendo". *Quizá*, because choosing isn't the only way out: if the file goes back to the priority's value by any means, its sessions count again,
and they also need all the rest they always need (target, limit, resolution). Keeping it, leaving it as the player's own, or going back, each makes
the file and the priority agree, **as long as the test's value isn't the priority's till it's kept** (see "One card", below). If nothing was applied (25), there's nothing undecided.

## With the pad, in 854 × 508

| | |
|---|---|
| Focus | white, with a ring; the focused button is white too. Never colour alone |
| First focus | on a button only if it does no more than open something, or say "got it" (01, 05, 09, 11, 19, 25, 30). On **not doing it** in what commits (03, 18, 21, 29). On what's to be read, and not on an answer nor a change, in 06, 07, 08, 27, 28 and every result: A pressed out of habit answers, applies and keeps nothing. On the figures of a result, A opens the sessions they come from (10) |
| A card that changes by itself | the focus goes to what's to be read of the new one, never to the button that took the place of the one it was on (05 turning into 07) |
| Order | top to bottom, one column in the panel. Dialogs end in one row: not doing it on the left, doing it on the right |
| 03 · 04, leaving | «Atrás», and B: back to the offer, that's still there. Looking isn't turning it down: only «Ahora no», in 01, 02 or 26, does |
| 03 → 04 | up from the buttons to the two ways; left and right between them, A chooses. With a place, the text is next down. Empty or blank, "Empezar" says it needs a name or the other way |
| A | only what the focused button says. No hold, no shortcuts |
| B | «Salir», or not doing it. It never accepts, applies, ends nor goes back: «Volver a Alta» is a button, and only that |
| Coming back | the card keeps its place and the focus returns to the button that opened the dialog, also after reloading its data |
| Fits | every card shown fits without scrolling under the tabs. In the real panel the card goes first, above the target, while there's something to answer or choose; otherwise below it. Longer texts scroll with the focus. Steam mounts dialogs without the panel's styles: they carry their own (u3, V1) |

After closing the game, with a place: a toast, "¿Jugaste donde la prueba? Respóndelo en SweetSpot", with neither the game's nor the place's name
missing from 06, where it's answered. Once given it can't be changed: `session()` takes each one once. No toast for anything else but its end.

With Power Control setting the power, 03 and 04 have one line more before anything's accepted: "Abre SweetSpot con el juego en marcha, al empezar y
antes de cerrarlo: si no veo el límite, la partida no cuenta".

## Texts for each reason

`paused` says the first that's different, with both values: *now* and *in the test*.

| `FIELDS` | es | en |
|---|---|---|
| `power_limit`, `power_source` | Límite de potencia · Quién pone la potencia | Power limit · Who sets the power |
| `fps_limit`, `target`, `goal` | Límite de FPS · FPS objetivo · Prioridad | FPS limit · FPS target · Priority |
| `plugged` | Con cargador · Con batería | On the charger · On battery |
| `screen`, `size`, `device` | Pantalla · Resolución · Consola | Screen · Resolution · Console |
| `graphics_state`, `frame_generation` | No puedo leer los gráficos · Generación de fotogramas | I can't read the graphics · Frame generation |
| `unknown` | No sé cómo se está jugando ahora | I don't know how it's being played now |

| `thrown.why` | es | en |
|---|---|---|
| `another_context` | jugaste con otro {campo}: {ahora}, y la prueba va a {prueba} | you played with another {field}: {now}, and the test is at {test} |
| `power_not_fixed` | la potencia cambió mientras jugabas, o no la conozco | the power changed while you played, or I don't know it |
| `context_unknown`, `graphics_unknown` | no sé con qué ajustes se jugó | I don't know which settings it was played with |
| either of the first two with Power Control setting it and its limit missing | 12 | 12 |
| `other_graphics` | tenía otros ajustes gráficos | it had other graphics settings |
| `changed_while_played` | algo cambió mientras jugabas | something changed while you played |
| `no_verdict` | muy pocas lecturas, o de menos tiempo (under 5 minutes a session isn't noted at all) | too few readings, or of too little time |
| `identity_in_doubt`, `in_doubt_since` | SweetSpot no la vio entera | SweetSpot didn't see all of it |
| `identity_conflict` | está guardada de dos formas que no coinciden | it's saved in two ways that don't agree |
| `already_counted`, `already_seen` | ya estaba apuntada (not shown: it's no new session) | it was already noted |
| `controlled_trial` | es de «Comparar dos límites» | it belongs to “Compare two limits” |
| `opened_before` | se abrió antes de este paso | it was opened before this step |
| `enough` | ya hay 3 de este lado | there are 3 on this side already |

| End | es | en |
|---|---|---|
| hint, `better` / `same` / `worse` | Parece que ayuda / que no da nada / que va peor, sin confirmar | It seems to help / to give nothing / to go worse, not confirmed |
| `unclear`, also with 2 before and 3 after that don't agree | No está claro: las partidas no coinciden | It isn't clear: the sessions don't agree |
| `no_reference` | Una partida de antes ya no vale y no queda con qué comparar | A session from before no longer counts, and there's nothing left to compare with |
| `stopped` | La terminaste tú | You ended it |

## Next to block 07: one question at a time

Both would ask the player for sessions, and each needs still what the other moves: the graphics test holds the limit still
(`context`), and the search for the limit (`powersearch.py`) holds the graphics still (`same_config`).

1. **Only one proposal is active in each game**: a test, a limit, or today's learning's. While a test is accepted, the ones that compete with it wait:
   07 says what it knows of each limit and proposes none (22), and so does today's learning, graphics and watts. The same with a limit being
   looked for, once the player took it.
2. **What doesn't wait**: every session is measured and kept; the notice that the target's held less (28); ending it, always; and **the way back
   to what held**. That one isn't a competing proposal: if a limit lowered before no longer holds, it's said, with "Terminar la prueba" next to
   it, and once it ends putting the limit back is the first thing proposed. The player may also change it by hand at any time: the test pauses.
3. **After each result it's worked out again**, from the objective, the context and what's been played since. There are no turns nor lists to go
   through: one result doesn't call for the next one, and "nothing to propose" is an answer.

| What the last two agreeing sessions say | What may be proposed |
|---|---|
| it falls short: **getting the performance back comes first** | what held before, if something was lowered or raised since and that's when it stopped holding |
| · having drawn all it was allowed (`cause: power`) | if not, a step up of the limit (07); and if there's none to propose (the player's own limit, the most already, or turned down), a lighter setting (06) |
| · with the GPU busy | if not, a lighter setting (06) |
| · and nobody knows why | nothing; it says so |
| it's held smoothly, with room to spare, in Balanced or Quality | more image (06), or if there's none worth trying, a lower limit (07) |
| the same, in Battery | a lower limit (07) |
| it's held, and nobody knows how smoothly | nothing that spends that margin |

4. **It isn't insisted on, and it doesn't go round in circles.** What's turned down, tried or ended is noted: the change with all its keys and
   values, the version, the objective and the context it was offered in. By itself:
   - the same change isn't offered again there. Another session that says the same isn't news; another version, objective or context is. **The
     power limit alone doesn't count as another context for this**, and neither does the charger, unless its own two sessions say what the
     others didn't: another cause, or the target held and now not;
   - a step of a setting turned down takes away that way of that setting from where it is, whatever its size: a smaller one right after would be
     insisting. **Nothing else**: the next one worth trying may still be proposed;
   - nothing is offered that goes back to a combination of graphics and limit already left behind there, but for getting back what held;
   - so a new limit doesn't bring back a test already ended, though `gains.key_of` includes it and 06 would take it for unknown.

   **Asked for by the player** (30), any of them may be repeated.
5. **What the player has comes before both**: a limit of their own is held still by 06, and 07 proposes none (`manual`). With Power Control, 07
   is out (`external`) and 06 only with its limit seen. With an Auto-TDP, neither: the power isn't still.
6. **A limit changed half way pauses the test**, whoever changed it, and is never put back. The test doesn't ask for another limit, nor 07 for
   other graphics.
7. **After keeping or going back, 07 starts over for those graphics**: what it knew of the limits was with others.
8. **Once 07 is connected, who proposes watts is 07**, and `learn.decide` stops doing it; 07 has to take over its way back too. Till then it's
   today's learning, as now. Never both.
9. **Nothing is changed by itself**, whoever proposes it.

### One card with today's proposal

The same two sessions that offer a test make today's learning recommend a step at once. They're **one card** (01, 26) if what the file would end up
with is the same: the same keys, **mirrors included**, and the same value in each, by as many steps (`watching.py` calls it `same`). The card is
the test's, and "Aplicarlo sin comparar…" is the second button, with its own confirmation (29).

If they don't coincide (two steps against one, a mirror the player fixed, another setting), they aren't told as one. Only one is shown, by 3 above,
and its button writes exactly what it says. When they lower the same setting by different amounts, only today's is shown, to get
the performance back: with the values the file would really end up with, what the player fixed left alone, and the keys that go with it. A test of
another step isn't offered as if it were the same. "Aplicarlo sin comparar" is only there if that change is the only thing Optimize would write.

**Today's step can't be written down before the player answers.** `_learn_from` puts it in what's learned as soon as the two sessions agree, and
`_apply_tune` makes it the priority's own value: the panel would show it as pending, Optimize would write it, "Ahora no" would turn nothing down,
and with High back on the file the game wouldn't be at its priority's. So, connected, a step that makes one card with a test is only noted as an offer:

| The player | The priority's value |
|---|---|
| hasn't answered, turns it down, or goes back | the one before (High) |
| applies it without comparing | the new one, as today |
| starts the test | the one before, till it's kept |
| keeps it, after a confirmed gain | the new one |
| leaves it as their own | theirs, as any edit by hand |

## What's missing to connect it

| | Today | Needed |
|---|---|---|
| A session's own name and whole print | noted in new sessions since step 1 ([IDENTITY](IDENTITY.md)); older ones have neither | whoever offers has to read them; with older sessions alone nothing can be offered (`offer()` finds no reference) |
| **The place, answered later** | `session(…, here)` takes the answer as it closes. Told again with it, it's `already_counted` and stays without a place | keep the closed session waiting for its answer, and give it to `session()` when it's answered or when the game is opened again (no answer) |
| **Going back from a confirmed gain** | `outcome()` only offers `keep` | offer `back` too: the values are in `reference` (13). Its own PR, pure |
| **Only 2 sessions before** | with the change on the 2 can't be 3. If it isn't confirmed (no place, a "no", or they don't agree), after 3 more it still waits for the 14 days | end it at 2 and 3. Its own PR, pure |
| Holding back only what competes | `holds_learning()` is one yes or no | the session is still classified, and the notices and the way back still come out: only new steps wait |
| The notice of a session that's worse | nothing compares one session | `performance.verdict()` of the last one against the ones before, and its FPS and lows by `gains.noise`, with no conclusion from it (28) |
| Reading a note | — | always through `experiment.read()` before anything else: it's what ends one that an earlier version left open at 2 and 3 |
| Going back to an earlier version | one that doesn't know an end (`three_after`) reads the note as damaged, and offers nothing | nothing's connected yet, so there are no such notes: the ends have to be settled before it is |
| When a session was opened | records only keep when they ended | needed for `since`: only what's opened after accepting, or after the change was read back |
| The order as the game closes | — | the session first, and only then the write and `applied()` |
| What "Ahora no" keeps | `withdraw()` leaves nothing: the same offer would be back at once | a note of what was turned down: its keys and values, version, objective and context |
| An Auto-TDP | `offer()` doesn't refuse it: an offer with no sessions, that would never have any | don't offer it |
| Today's step, held | `_learn_from` writes it in what's learned at once, and `_apply_tune` makes it the priority's | only noted as an offer till the player answers (above). Without this neither "Ahora no" nor going back is true |
| Skipping what's turned down | `gains.propose()` gives the best one only, and `learn.decide` the first of its list: with that one turned down, nothing else would ever come | both take what to leave out |
| A hint, kept | `remember()` only keeps what's confirmed; `watching.py` calls `gains.conclude` by itself for the hints | do the same as it ends. The figures aren't kept in it: 02 says none |
| Which was chosen at the end | the ended note goes on offering | note `kept`, `back` or `mine`, and close it |
| Why a session was left out, with its figures | `thrown` keeps names and a code, the last 20 | find it in the history by its name for 10; if it's gone, only the reason |
| What was different in it | `another_context` doesn't say what | compare it with `context` as `seen_context()` does |
| Days left | `gone`, `IDLE_S` | `ceil((IDLE_S − gone) / day)`, after `tick()` |
| Where it's kept, and one hand on the graphics | — | `experiments.json`; `_learn_from` asks `holds_learning()`; `_check_session` goes away |
| Knowing of an edit | `apply_graphics`, Learn and Restore each write by themselves | all of them, and what's read as the game closes, tell `edited()` |
| Asking for it again after a hint | `propose()` tells the hint | a request noted by the player: it isn't offered by itself (02) |
| The search for a limit, with an end | `powersearch.py` is worked out each time: nobody accepts it, and it never ends | accepting it, ending it, and 14 days with no progress, as a test. If not, it'd hold today's learning for ever |
| Going back once it's been kept | the note is closed | today's Restore, that puts back all the graphics. A way back for this setting alone would need `reference` kept: not promised in 13 |
| One proposal at a time | — | which one is active, and what was turned down, tried or ended, by game; and a pure function that chooses from it (above) |
| One card with today's | `watching._beside()` tells `same`, to watch only | the same comparison, with the file's own values, where the card is made |

INTEGRATION's table of states (`playing`, `kept`, `back`…) was written before the module. The ones there are: `offered`, `accepted`, `applied`,
`ended`, with `paused` and `end.why` besides.

## Provisional design decisions (Dec 23)

Taken under delegated supervision of the design. They hold for the simulation and these screens, and may change.

1. **It ends with 2 before and 3 after** if there's no strong conclusion sooner. Without a confirmed place the third is needed though the two agree.
   The 14 days with no progress stay as the most it waits.
2. **One card** when the effective change is the same, how much and mirrors included. Applying it without comparing is there, second and said as such.
3. **An accepted test makes competing proposals of power wait.** Measuring, the notices, ending it and the way back don't. That the target isn't
   held is never hidden.
4. **No exhaustive turns.** One active proposal, worked out again after each result; performance first if it falls short; no insisting, no going
   round in circles, and repeating it if asked. No change by itself.

## Blind reviews

**Of the first drawings**, before these decisions:

- **A new player with a pad**, who only saw the pictures. Understood the way through and the difference between a hint and a confirmed result.
  Changed: two texts that contradicted each other on whether a session with a "no" counts; "Volver" meaning both leaving and going back; the first focus
  on applying and on keeping; a green tick on a bad result; how many sessions, and which way can never confirm; and a dozen words. "Consumo APU" stays:
  it's the panel's word today.
- **Both looked again** at the redrawn ones: nothing blocks. The last touches after that (first focus in 15, 20, 23 and 27, 14 at 2 and 3, what a turn is,
  an end for the search of a limit, some words) haven't been looked at again.
- **A technical one**, against the modules in main. Changed: a third session "of each", that can't be; today's learning also held while a limit is
  looked for; the two blocks taking turns for ever; figures in 02 that aren't kept; the reason for 12; a session of 3 minutes, that isn't noted;
  and the screens that were missing (25, 26, 27).

**After the provisional decisions**, the same two:

- **The player**: no first focus changes anything, and the figures agree. Changed: 03 and 04 say «Atrás», for looking isn't turning it down; where
  "Pruebas de este juego" is; what Restore undoes; how to go on in 28; "frena mis consejos", that said little; whether 60 is held, in words, in 13,
  17, 20 and 23.
- **The technical one**: today's step was already the priority's before the player answered, so turning it down and going back weren't true; getting
  performance back had no way out with the player's own limit; one refusal took away all the other tests; 28 couldn't come out as it was
  written. All of it is in the text now.
