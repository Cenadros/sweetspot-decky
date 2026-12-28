# One proposal at a time: choosing among block 06, block 07 and today's learning

**Status: a pure module, `py_modules/advisor/proposals.py`. Nothing calls it, shows it nor writes from it.** Made-up games only. It follows
"Next to block 07" in `docs/design/b06/SCREENS.md`, whose decisions are provisional.

`choose(rows, game, log, notes, test, searching, asked)` looks at one game's sessions and gives the one thing that'd be proposed, or why there's
none. It's worked out again each time: no turns, no queue. All that's kept between times is a short log of answers.

## What it says

| | |
|---|---|
| `proposal` | one, or `None`: `source` (`test`, block 06; `limit`, block 07; `today`), `moves` (every key and value the file or the limit would end up with), `back` (it gets back what held), `test` (`gains.propose()`'s), `uncompared` (it can also be applied without comparing, as a second option) |
| `why` | why there's none: `not_enough`, `they_differ`, `holds`, `smoothness_unknown`, `resolution_unknown`, `cause_unknown`, `limit_pending`, `nothing_left`, `the_games` (it falls short, and what's left out for being written by the game could still go down, or it isn't known: it's neither that nothing's left nor a reason for more watts or fewer FPS), `test_open`, `test_paused`, `search_open`, `cant_now`, `goal_differs`, `control_differs`, `limit_differs`, `graphics_differ` (the priority, who sets the power, its limit or the graphics aren't now the ones of those sessions), `game_unknown` |
| `target` | how the last session played like now held its target. Always, whatever else it says |
| `notices` | `short`; `worse`, the last session with the test's change; `recover`, what held before, to be got back once what's going on is stopped |
| `exits` | with a test: stopping it, and stopping it and going back if its change is still in the file as it was put, and the game doesn't write any of it by now |
| `undecided` | what a test that's over still offers. It holds nothing: only its own settings are left to its own card |
| `edited` | the test's keys the player set or changed since, that its note doesn't know of yet: whoever keeps it has to tell it (`experiment.edited`), and the log that it ended (`answer(…, "ended")`), or once the note is gone it'd be offered again |
| `waiting`, `passed` | who had something to say and waits; what wasn't offered, and why |
| `writes` | always none |

## How it chooses

From the last two sessions played **exactly as it is now** (`evidence.same_config`, limit, charger and graphics included), each session once
(`identity.proving`):

1. **It falls short**: first what held before what was changed since (`learn.decide`'s undo, or the limit block 07 knows to hold). If not, by
   its cause: for want of power, a step up of the limit, and if there's none, lighter graphics; with the GPU busy, lighter graphics. With a
   cause nobody knows, nothing else, and it says so.
2. **It holds smoothly, with room to spare** and its resolution known: more image in Balanced and Quality, and if there's none, a lower limit; in Battery, a
   lower limit.
3. Anything else proposes nothing.

**Block 06 and today's learning over graphics**, by what the file would end up with, mirrors included and without what the player set or the
menu hides:

| | Shown |
|---|---|
| the same keys and values | one: the test, with applying it without comparing as a second option |
| the same setting by another step | **only today's**, with its own values. No test beside it |
| different settings | the test's: it goes by what each setting is known to give |
| only one of them has something | that one. Without a whole print or two sessions to compare with, there's no test |

`uncompared` also needs nothing else pending to be written by Optimize.

**The watts are block 07's.** Of today's learning only its way back to a higher limit is taken, and by neither with a limit of the player's own,
Power Control, an Auto-TDP or no known steps.

## Without insisting nor going round

- `answer(log, proposal, how)` notes `refused`, `applied`, `ended` (`kept` as applied; `tested` notes nothing), and says what'd be recommended from then on: **only
  after applying it or keeping it**. Offering it doesn't touch what's recommended.
- On a console nobody knows, only the answers given on this installation count (`answer(…, mark)`, [IDENTITY](../b06/IDENTITY.md)). The rest stay in the log.
- What was answered isn't offered again by itself in that version, objective, screen, resolution and hands on the power. The limit and the charger
  aren't another place. Another cause is news: another session that says the same isn't.
- It's **one way of one setting from where it is**, whatever the size of the step. The rest stay open: with one left out, the next one is asked for.
  What was tried closes only that very step, to where it went.
- It never goes to graphics and a limit already played there, but to get back what held (with the same charger), or to a limit block 07 asks to
  see again, that asks a few times at most. Those are only closed by turning them down.
- If today's step of a setting was already seen not to be enough, or can't be told how it'd be left, a smaller one of the same isn't tested instead.
- `asked` skips all this, and nothing else: not what the player set, a test going on, nor two sessions to compare with. It's theirs to ask: also
  for more image while it falls short, and the notice that it does still comes. It opens that and no more: with a search or a test going on,
  what was turned down stays so.

In 1,440 made-up lives (24 seeds) no step was ever taken twice. Nobody moved anything by hand in them: if the player does, it may be.

## How it is now comes before anything

Looked at first, and by nobody skipped: neither what's asked for, a search going on, nor the way back.

- **A limit already asked for that isn't there yet**: nothing till it is.
- **The context given has to be the one there is**: the priority, who sets the power, an Auto-TDP or not, the limit and the graphics in the file. If one of
  them isn't, those sessions say nothing of now. A game with no limit of its own goes by the one in force, and isn't a difference.
- **No test with an Auto-TDP, nor with nobody knowing** whether there's one, whatever its sessions were played with.
- **Only limits the console takes now**, among its steps and within its least and its most, for the way back too and for what's said to be there once a test is stopped. Never the nearest one.
- **What the player set, at the very same value too, or changed, ends the test**: with one key of a pair, all of it. Neither going back nor keeping it is
  offered, though the note is still open or knows nothing of it.

## With something going on

An accepted test, paused or not, leaves no other proposal. Every session is still looked at, the notices come out, and it can always be stopped. A
search of a limit leaves only its own next one, and its own way back.

What's damaged is left out by itself: a session, an answer of the log, the notes, a test (with its way back, if it can still be told). Without knowing
how the game is, or with something in it that isn't what it should be, nothing's proposed, and what's going on can still be stopped.

## What it needs before connecting it

| | Today |
|---|---|
| **Today's step, only offered** | `_learn_from` writes it into what's learned as soon as two sessions agree. It has to wait for `answer()`, or turning it down means nothing |
| **Today's learning skipping what was answered** | `learn.decide` takes the first of its list. Here it's asked again without the ones left out; by itself it'd go on saying the first one, and "without comparing" would do another thing than what's shown |
| **One print** | worked out by `prints.py` (below), from the files: `game["print"]` (`now`), `game["prints"]` (`steps`) and `game["context"]` (`context`). Without them it's `graphics_differ` or `print_unknown`, and nothing is offered |
| **`context`, from the present** | the charger, target, FPS limit, screen and version are only told by it, so nothing here can see that they aren't so any more. It has to be worked out as the game is at the moment, never copied from the last session |
| With Power Control | its limit is only known with the panel open or as the session closes: asked at another time it's `limit_differs`, or nothing known. It has to be asked then |
| A session's own name and whole print | step 1 of block 06's INTEGRATION. Till then no test can be offered, and it's all today's |
| Where the log is kept | by game, whole or not at all, and along with a shortcut that changes hands |
| An accepted search of a limit, with an end | `searching` is given from outside. Nothing starts it nor ends it |
| What today's learning remembers | `last_raised`, `last_lowered`, `undo_first`, `floor` and `no_raise` (that the plugin mixes with each row's `cap` today) come from `tune.json`. `last_raised` isn't the last one noted, but the last that can go back (`observed.goes_back`), and if the first of some raised as one is the player's by now, the game needs `rest` too (`observed.rest_up`): without it, that way back isn't proposed. On a console nobody knows they have to be signed as they're learned (`watching.sign_learned`); its settling, its check of the first step (`_check_session`) and its votes since the last change aren't here |
| What else Optimize would write | `pending`, worked out from the file |
| With a test's change on, or undecided | those sessions aren't at the priority's graphics and teach nothing (`not_at_goal`): the target and its notices are told, and no cause is |
| The words and where it's shown | block 06's screens, not built |

## What the game writes by itself

Optimize doesn't write it, so it's never moved: neither up nor down, as in the plugin ([APPLIED](../b06/APPLIED.md#a-step-down-that-optimize-doesnt-write)), by itself nor by being asked, nor what goes with it; nor back, where the plugin still says it of the only one raised. It's told in `passed` (`the_games`, or `group_split` of some that go together).

- **It's no reason for anything else.** Another setting is looked at as if it weren't there; the watts come only of what was measured, or of a limit that held.
- **`nothing_left` only if it's known to be at its lowest**, by the value in the file and its scale. If not, `the_games`. That's when it falls short: with room to spare `nothing_left` is said all the same, and `passed` tells what was left out.
- **Only what Optimize can write goes back.** Of some raised as one, the game's stays and the rest go back; if the game's is the one that names them, only while it's at the same value as the rest, for else what they were raised to isn't known. Of a test, neither going back nor keeping it is offered: with a pair, if the game took over only one, the other stays as the test had it, and it's for the player to put it back.

What it doesn't see:

- **Only the values it's given.** That a key is twice in its file, in two files or in a comment (`discovery.only`), it isn't told: its lowest is as good as the reading. Whoever connects it has to leave out of `values` what isn't known for sure.
- `by_the_game` goes by key, not by file: with one key in two files, and only one the game's, it's left out whole.
- With real prints, going back by halves has none yet (`prints.steps` takes the game's as part of the group): it's left out, `print_unknown`.
- A test under way goes on while the file has its value, though the game writes that setting by now. If the game leaves another value, it's over as if the player had changed it (`edited`): who did it isn't told apart.
- With the player's own on the first of a group, `observed.rows` leaves the row out: one that goes with it and is the game's is then `the_games` even at its lowest.
- `watching.py` ends a test it's following when the game takes its setting over ([WATCHING](../b06/WATCHING.md#what-the-game-writes-by-itself)). Here, where the test is somebody else's note, it's only left with nothing but stopping it.

## The prints of the real files (`prints.py`)

**A pure module too; nothing calls it.** A session's print is `_gfx_now`'s: file, key and the text of each value the priority writes and the game
doesn't set by itself. It's an identity, not a meaning: `0.50` and `0.5` are one setting and two prints.

- **Its readers and writers are the plugin's own** (`GETTERS`, `SETTERS`), given from outside: how a value is read or written isn't said twice. It's
  given the texts already read, and where each file really is, for one may go by two names.
- **The print there'd be** (`after`) is worked out as it'd come to be: all that Optimize would write is written on a copy, in the profile's own
  form, and read again. Changing only the value in what was read isn't it: writing puts the rest in the profile's form too.
- **The same graphics may go by several prints**: as the file says them, and as Optimize writes them. `steps` gives them all, the one written first,
  and the selector takes any for the same place. One noted long ago in a third form isn't known: that change may be offered once more.
- **Sessions from before stay as they are.** Their print isn't touched nor worked out again, and it's the same function (`identity.classic`).
- **How it is now is never taken from how it was**: `context` takes what's noted at the moment and `now`'s print, and refuses a session.

**With real prints, no graphics are proposed without the print they'd have**, one that isn't the one there is: not today's step, a test, a way back, what's
said to be there once a test is stopped, nor what the player asks for (`print_unknown`). Going back from a test isn't one of them: what it was is in its
note, and it goes on being offered. All that goes together is put together first, from the files' side and from every row, and through one another: a
change that leaves one out has no print.

There's no print, and it says why, when: a value can't be read; the change is none, or isn't from the value there is; a key isn't written by
the priority, is the game's, was set by the player or captured; the same key is in another file and it isn't said, or only one of them moves; a mirror is left
out, or they don't agree; two of its paths may be one file (a linked folder: each would be written from its own copy); Optimize would write something else too; its writer can't, or what it wrote isn't read again.

**To connect it**: `entries` are the priority's as `_load_profile` gives them at that moment, with nothing learned waiting; `places` by `_expand`, and `real` with its links followed;
`texts` by `_read_raw`, all at one time; `game_sets` from what's noted of the game; `fixed` from the player's own values; `mirrors` from the table's `also`.
Unreal's second place for its groups (`CustomScalabilityGroupSettings`) has to come as a mirror. What `_apply_tune` undoes for turning on frame generation isn't foretold: `gains.propose` already leaves
it out. A file that can't be interpreted (`opaque`) has no print there'd be. `experiment.offer` takes the same two prints.

## For the next blocks to look at

- **A game with no limit of its own**, played with the one in force: today's learning goes on with its graphics. Block 07 doesn't take those
  sessions for its limits, and block 06 needs the game's own, so neither a higher limit nor a test comes out: short for want of power, lighter
  graphics is all that's proposed.
- With the graphics at their lowest, the GPU busy and watts left unused, today's learning goes up a step; block 07 doesn't, for more isn't
  known to help. Here it's block 07's answer: nothing.
- A pair with one key set by the player: neither a test nor today's learning is offered for half of it ([GROUPS.md](../b06/GROUPS.md)). Only going back leaves
  theirs and moves the other one, and `steps` gives its print.
- One setting in two rows, with only one of them naming its mirror: `gains.propose` looks at each row by itself. That half isn't offered: here the rows are
  joined first, and with real prints it has none.
- **Seen on the way, in the plugin as it is**: with a priority that writes one file by two paths, one of them through a linked folder,
  `_apply_graphics` works out each path's text apart, and what the first one wrote is undone by the second. No two paths of the bundled profiles end in one file name.
- `_apply_tune` moved Unreal's second place with its group also when it's that one the player set. It no longer does: what they set there stays. `after` abstains there (`mirror_left_out`).
- A mirror the game's menu hides, that the player didn't set: the selector would leave it out of today's step and `_apply_tune` doesn't, so that
  step isn't offered (`mirror_hidden`), and the next setting is looked at. Which of the two is right has to be settled before connecting it.
