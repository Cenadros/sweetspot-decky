# Block 06 · Each session's identity and whole print, noted

**Status: step 1 of [INTEGRATION](INTEGRATION.md), connected in `main.py`. It's noted and nothing else: nothing decides by it, learns from it nor
shows it.** Tested with made-up games. Not tried on a console.

## What's added

| Where | What | From |
|---|---|---|
| `sessions.json`, a new session's row | `id`: `{"sid", "launch", "part", "doubt"}` | `identity.opened`, as the game opens |
| the same row | `ctx0.whole` and `ctx1.whole`: every setting that matters, in short marks | `identity.graphics`, next to `ctx0` and `ctx1` |
| `evidence.json`, its sample | the same `id`, and `whole`: `{"v", "print", "loose", "why"}` | `identity.short`: only if it was the same at both ends |
| `open_sessions.json`, with the plugin's working files | `{game: {"sid", "launch", "part", "offer"}}` while it's open. `offer`: optional, next section | so that a reload knows which it was, and what was recommended then |

**What there was is as it was**: `evidence.sid`, `gfx.print`, the verdicts, the proofs and their ways. They're added as the row is kept, after everything's been
judged: who learns gets the record it always got, and the panel is told it without them (`identity.bare`). Older rows aren't touched nor given one;
older versions of SweetSpot ignore them.

## When it isn't sure

- **A reload with the game open**: the same launch (the console's boot and when its oldest process started, only as a hash) is the same session, as another part,
  `resumed`. If it can't be told, or it's another, `unseen`.
- **Already open when the plugin came**, with nothing noted: `unseen`. A damaged note isn't "nothing was open": `unseen` too.
- **Closed and opened again** between two looks of the watcher (5 s), or within the 10 s it waits: it's still one session, as today; it's looked at each time, and
  if it isn't known to be the same launch there may be two in it: `unseen`. A game whose oldest process ends while it goes on says the same: it's a doubt too many,
  and not one too few.
- **Found when it had been open for over 30 s** (the watcher was busy), or when its processes can't be told: `unseen`.
- **The console was turned off with it open**: another boot, seen from its start: no doubt.
- Any doubt, and `identity.proving` counts it for nothing. It stays in the history, and today's learning goes on as it does with it.
- **The screen can't be told**, at an end or for a moment: the session is recorded with its identity and what was measured, says so (`lost`), and has no sample in
  `evidence.json`: as before this.
- **`generic`**, the name of every console nobody knows: see below.
- **A controlled trial's session** has `id` and no whole print: its context starts at its window, and the print wasn't read then.
- **The whole print can't be told** (`why`): a file that can't be read or is over 512 KB (a registry, 4 MB), a setting said in two ways, or more than 100 that matter
  or 3000 of anything ("many": it'd take too much room in the history, or too long). The session is recorded all the same.

## What was recommended as it was opened

A session says something of what it was opened with: it doesn't note as in place, vote on nor take back what another process has offered since. Whoever sees it open has that in memory. For a reload with the game
open, `offer` has **two marks** (`main.py`, `_offer_print`): what's recommended of the game, and the same without what's on offer, that goes once it's noted that it's in place.

- **They only say whether it's still the same.** They're hashes made with the session's own name and whose the game's id is: no watts, settings, votes, notes, dates nor paths are written, and another session's, or another game's under the same shortcut, are others. It isn't a secret: with the note at hand, what's recommended can be guessed and checked (`tune.json` is on the same console). They go with the note, at the close.
- **They're the first one's**, reload after reload, and also if the same backend opens it again because the first time failed half way. What there is by then is never taken for what there was.
- **With nothing to go by, it's recorded and nothing else**: it neither votes nor takes anything back. That's an older version's note, a damaged one or none, one that can't be read or couldn't be written, another launch, or one that isn't known.
  An older version that takes the session over writes its note without them.
- **What they can't tell is left out too**: an estimate, which comes from other places; and anything else learned of the game meanwhile, even for another place.
- **They're of what's understood.** An entry that turns odd by the reload, or that's put right, isn't what the session was opened with. And one that's there by the close and isn't understood may be what a newer version recommends: if it wasn't there
  as the session was opened, or there's been a reload and nobody knows, the session leaves it as it is.
  Whoever only sees an offer in place (the panel) has no opening to go by: if it comes from an older entry, that says nothing of one of this place that isn't understood, and it's left as it is and the offer goes on being on.
- **The note is changed by one at a time** (the folder's turn), so an old backend that closes late doesn't take away what a newer one has just noted. If its turn doesn't come, an opening isn't noted, and a close leaves its note.

This was decided under delegated supervision, and is provisional. Tested with made-up games only.

## A console nobody knows

Its sessions all say `generic`, so data brought from another one couldn't be told from its own. **Each installation has a random mark** (`identity.new_mark`), and each session
its seal (`id.install`: a hash of the mark and the session's own name).

- **Only on `generic`**, made the first time a game opens there. A known console has none: it says which it is.
- **It says nothing**: it doesn't come from the hardware, the account nor the date. It's in one file (`install_mark`, readable only by its user) with the plugin's working files,
  not with the settings, so it doesn't go along with a copy of these; nor is it (or one half made) in the copy made before an update, in the log or in what the panel's told. Nothing sends it.
- **The seal is another in each session**: two of them seen elsewhere don't even say that they're of one installation.
- **Whose it is** (`identity.ours`): with this installation's mark, its own. **Not** the ones from before there was a mark, another installation's, or this one's if its mark is lost or
  damaged (another is made), or couldn't be read when they were played: they stay in the history, and are no reference nor candidate. Nothing's migrated nor sealed afterwards.
- **Who goes by it**: `experiment`, `watching`, `powersearch` and `proposals` are given the mark. Another's sessions are only looked at to tell which are one session and which are in
  doubt; after that they neither count for the graphics, the watts (by itself, asked for, with a search open or to get back what held), nor vote, nor move, pause or end what's going on. With no
  mark, no `generic` session counts. `drain` too: another battery's drain says nothing of this one's.
  They're still not connected.
- **What was going on under another mark** (`experiment.resume`, that whoever loads one has to use, and not `read`): it isn't gone on with, and nothing's concluded from it. If its change is in
  the file, going back is still offered. If the mark can't be read for now, what's noted isn't to be written over.
- **What isn't a session is signed too** (`identity.signed`): next section.
- **Today's decisions go on as they were**: learning, proofs and the panel don't look at it.
- **Another's that ended in the very same minute** as one of its own puts that one in doubt: both say `generic`, and `identity.names` goes by that too.
- **What it can't tell**: somebody who copies the plugin's working files too takes the mark with them.

## What's learned and answered on a console nobody knows

The contract for whoever connects it. Everything's given the mark (`game["mark"]`, or the last argument), and nothing keeps it: only seals.

| | How it's told whose it is | With another mark, with none, or from before there was any |
|---|---|---|
| `proposals`' log of answers | each answer has `of`: the seal of all it says | kept in the log, and says nothing: neither what was turned down, applied nor ended |
| `gains`' notes (what each setting gave, tries, what was seen, hints) | the context's name has the seal at its end (`key_of`) | kept under its own name, and isn't found. With no mark nothing new is noted |
| `watching`'s votes | as the notes | the same |
| Today's learning, as it's given in `limits` (`floor`, `last_raised`, `last_lowered`, `undo_first`, `no_raise`) | whoever keeps it signs it as it's learned (`watching.sign_learned`) | left out. What the console takes (`min_w`, `max_w`, `step_w`) stays |
| A test going on | `experiment.resume` | not gone on with; with its change in the file, going back is still offered. That the player undid it there bars nothing here. `watching` sets it `aside`, whole, and takes it up again when it's played there again, however long it waited. The same between a known console and one nobody knows |

- **A session's seal is another each time; these aren't.** The same thing said twice by one installation has the same seal, in another game too: they'd say it's one, so they mustn't leave it.
  And what was learned of a game has to be given for that one: its signature doesn't say which.
- **`gains.compare` isn't given the mark**: who calls it gives it only this installation's sessions, as `experiment` does.
- **Nothing's deleted.** Its mark back, what was its own is gone by again. In the log the last 100 of its own and the last 100 of the rest are kept, so that neither takes the other's place; with no
  mark none is let go.
- **Getting back what held** goes on by this installation's own sessions (`powersearch`), whatever is left out of what was learned.
- **An answer altered since doesn't match its seal**, and says nothing.
- **A row's `cap` is only what its menu or its table says.** What was raised once and didn't hold goes in `limits["no_raise"]`, signed: mixed with `cap` it couldn't be told apart.
- **A known console**: nothing's signed, and it's all as it was, with a mark, with another or with none.

## What it says of the player

Nothing: `sid` is random, and so is the installation's mark, that's in none of them; the launch is a hash that no other console nor boot repeats; the marks are ten figures of a hash, with no name, path nor value. They
aren't secret, though: who knows a game's settings can try their values, as with today's print. The log goes on without them.

## What it costs

Measured on an Ally X with made-up files, twice a session and never in the plugin's event loop:

| | Today's print | The whole one |
|---|---|---|
| 40, 150 and 1500 settings (ini) | 4, 4 and 9 ms | 4, 6 and 31 ms |
| a registry of 124 KB, 374 KB and 1.1 MB, 26 settings | 0.3, 0.8 and 2.5 s | 0.04, 0.1 and 0.3 s |

Which launch it is comes with what the watcher already reads. In the history, a row goes from 1.3 KB to 1.8 with 4 settings that matter and to 4.4 with 50. With 30
games of 30 rows each, and 50 settings, that's 3.9 MB instead of 1.1, and some 20 ms more each time it's read.

## What's next, and isn't here

Watching with real rows (step 2), showing it, experiments. `gains.names_of` still has to use `identity`'s before they're connected.
