# Block 08 · A diagnosis that can be handed over

**Status: a pure module, `py_modules/advisor/diagnostics.py`, that the player can see in the panel and, if they ask for it there, copy. It isn't kept nor sent anywhere.** Tried with made-up
games only. The preview, the copy and their texts are provisional design decisions, taken under delegated supervision, and not seen on a console yet.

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
- **`installs.json` is worked out once, and the screen and the charger are looked at once**, by the first game that needs it. The file, that has a row for each game, is read each time it's asked about,
  so that a change of hands is seen, and within one diagnosis it's only worked out again if its text is another. None of it is kept for the next one. It isn't a bound on the whole cost: each of those reads,
  several for each game, still takes, compares and copies all the rows, so those bytes may grow with the square of the games.
- `src/diagnosis.ts` tells it in the player's language from that very text, and shows the text whole at the end. One of another schema isn't told.
- If the panel was closed or left before it's ready, nothing opens.
- **Few games or sessions say more**: with one game, its state is that game's. The player has all of it in front of them before it can be copied.

## The copy

"Copy the diagnosis", at the end of the preview, after the exact content and after Close. Seeing it is one press and copying it is another: nothing's copied by opening it, getting to
the end nor closing it. What it replaces is said beside the button, before it's pressed.

- What's copied is **the very text on screen**. It isn't gathered again, nor is the backend asked for anything.
- **It's checked again there** (`sound` in `src/diagnosis.ts`): the closed schema with its own lists and bounds, plain ASCII, 16 KiB at most, and written the way the backend
  does, so that nothing can hide in it (a key said twice, spaces, something after it). One that isn't so isn't copied. The lists are the backend's: a test compares them.
- No network, file nor log. It only writes to the clipboard, never reads it: what was there isn't looked at, and can't be put back.
- **"Copied" is only said when the clipboard has said so**, within 5 seconds. With no clipboard, or if it says no, it's said that it isn't copied. If it doesn't answer, that it can't
  be told: a copy on its way can't be called back, and may still land. Nor can it be told if a copy of another diagnosis was on its
  way at any moment meanwhile, even if both have been answered by then: which one landed last isn't known. One that's never answered leaves the next ones of another
  text in doubt until the plugin's loaded again. Of those not answered yet, only 8 texts are kept, and the rest are counted.
- What it answers later isn't told, nor once the dialog's closed.
- The focus stays on the button, and what's said takes the notice's place without moving anything.
- It's the clipboard of the window the dialog's in: the panel's code runs in another one, without the focus. **Whether Steam lets it be written is not known**: simulated only.
- Once it's there, it's the player's: other programs may read the clipboard, and the desktop may keep a history of it.

## Not here

Where it'd be kept, any other way of taking it out of the console, and what it costs to gather on one. A new code in
`capabilities`, `evidence` or `performance` has to be added to its list: a test notices.

## Hypotheses

5 sessions, 1000 rows, 16 KiB, and 5 seconds for the clipboard. The console's model and a session or two of a rare one may say something of somebody: the player
sees them before copying it.
