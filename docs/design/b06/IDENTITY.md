# Block 06 · Each session's identity and whole print, noted

**Status: step 1 of [INTEGRATION](INTEGRATION.md), connected in `main.py`. It's noted and nothing else: nothing decides by it, learns from it nor
shows it.** Tested with made-up games. Not tried on a console.

## What's added

| Where | What | From |
|---|---|---|
| `sessions.json`, a new session's row | `id`: `{"sid", "launch", "part", "doubt"}` | `identity.opened`, as the game opens |
| the same row | `ctx0.whole` and `ctx1.whole`: every setting that matters, in short marks | `identity.graphics`, next to `ctx0` and `ctx1` |
| `evidence.json`, its sample | the same `id`, and `whole`: `{"v", "print", "loose", "why"}` | `identity.short`: only if it was the same at both ends |
| `open_sessions.json`, with the plugin's working files | `{game: {"sid", "launch", "part"}}` while it's open | so that a reload knows which it was |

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
  mark, no `generic` session counts. They're still not connected. `drain` isn't given it: whoever connects it has to leave out what's `foreign` first.
- **What was going on under another mark** (`experiment.resume`, that whoever loads one has to use, and not `read`): it isn't gone on with, and nothing's concluded from it. If its change is in
  the file, going back is still offered. `watching` starts its votes and notes over. What each keeps to know it is a seal of its own, never the same one twice. If the mark can't be read for now, what's noted isn't to be written over.
- **Not solved here**: `proposals`' log and `gains`' notes have no session in them. Whoever keeps them has to start them over with another mark.
- **Today's decisions go on as they were**: learning, proofs and the panel don't look at it.
- **Another's that ended in the very same minute** as one of its own puts that one in doubt: both say `generic`, and `identity.names` goes by that too.
- **What it can't tell**: somebody who copies the plugin's working files too takes the mark with them.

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
