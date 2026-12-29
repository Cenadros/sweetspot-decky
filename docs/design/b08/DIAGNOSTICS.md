# Block 08 · A diagnosis that can be handed over

**Status: a pure module, `py_modules/advisor/diagnostics.py`, that the player can see in the panel. It isn't exported, kept nor sent anywhere.** Tried with made-up
games only. The preview and its texts are provisional design decisions, taken under delegated supervision, and not seen on a console yet.

## The rule

What goes out is **counts and middle values, under names and codes written in the module, one by one**. Nothing that comes in is copied: no
free text, path, name, identifier, argument, place, date nor history. What isn't on the lists is counted as left out, and it isn't said what
it was.

| | |
|---|---|
| `schema`, `v` | `sweetspot.diagnostics`, 2 (1 had no `unsure_owner`). Another shape is another number |
| `plugin`, `device` | three numbers; the console's model, one of those known or `generic` |
| `games` | how many, in which state (`capabilities.STATES`), and for each part and each measure, its status and why |
| `sessions` | how many, their verdict and what decided it, why they prove nothing, and what changed while played. Each counted once |
| `metrics` | FPS and lows as a share of the target, APU watts, temperature, GPU, battery an hour, and minutes: how many, the middle one and the quarters, rounded |
| `left_out` | codes nobody knows, damaged, too many, out of range, and games and sessions of an uncertain owner (`unsure_owner`): how many |

- **With fewer than 5 sessions there's no middle value**: it'd be one session's.
- **The FPS are those the game drew**: not with frame generation, two targets, too short nor cut by its menus (`evidence.fps_ok`). Those are in
  `no_proof`. The battery's, from 5 minutes up.
- **Only the fields that are used are looked at**, of each session and of how it was played. The rest isn't even read.
- **Its size has an end.** Every list is fixed: at its fullest it's under 80 % of the 16 KiB it may take. It looks at the last 1000 games and
  sessions. One that didn't fit wouldn't be handed over, nor cut.
- **The games told are the last 1000 with something to tell, and of a sure owner.** If one of them is left out in the end, the next one has its place. The rest are
  `too_many`; `damaged` is only what couldn't be read. Looking for them has an end too: 3000 looks at shortcuts, that only many changing one after another would get to, and one at each game. From
  then on the places left are the games'.
- **It's checked twice.** `build` only puts in what's ours, and `text` asks `valid` again for exactly this schema before writing it.

## The preview

"See the diagnosis", at the end of "Your games". Nothing's gathered until it's pressed.

- `diagnosis_preview` (main.py) gathers it (`_diagnosis_facts`: each known game's state and capabilities, as the list of games has them, and the last sessions of all
  of them), and answers the document's own text or that it couldn't. If it fails, the log has only the kind of error. What looking at a game says there, as for
  the list of games, may have its id or a path: it stays in the console's log, as before.
- **It writes nothing.** Looking at a game notes things on the way: its original values, a target kept the old way, where its folders are, whose a shortcut is, and a
  damaged file of notes that's set aside. While `_ONLY_LOOKING` is on, none of that's done. The panel does it when it looks, as ever.
- So **whose a shortcut's data are isn't settled**, and what may be another game's isn't told: neither its state nor its sessions, only how many they were. Nothing's
  given to anybody nor moved: the panel sees to it when it looks, and then they're told again. That's a shortcut that opens another program or game, one whose options
  may open another, one that's gone, one two accounts disagree on, a change of hands cut short, one nobody's noted whose it is, and all of them while Steam's file or
  SweetSpot's own note can't be read whole (`_surely_its_own`). Nor are sessions
  kept under what isn't a game's id. In the panel they're in the one number of what's left aside; the text at the end has them apart.
- One that **changes while it's read** is read again, three times at most; if it won't stay the same it isn't told either. Steam keeps them all in one
  file: written at every look, none of the shortcuts is told.
- `src/diagnosis.ts` tells it in the player's language from that very text, and shows the text whole at the end. One of another schema isn't told.
- If the panel was closed or left before it's ready, nothing opens.
- **Few games or sessions say more**: with one game, its state is that game's. It's only on the player's own screen: to be looked at before any export.

## Not here

Where it'd be kept, any way of taking it out of the console, and what it costs to gather on one. A new code in
`capabilities`, `evidence` or `performance` has to be added to its list: a test notices.

## Hypotheses

5 sessions, 1000 rows and 16 KiB. The console's model and a session or two of a rare one may say something of somebody: to be looked at
before exporting it.
