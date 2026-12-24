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
- **`generic`**: the row says it, and nothing says which console of all those it was. No mark of this installation is made here: it's decided (a random one,
  local, only to tell references apart) and goes in a PR of its own. Till then, whoever uses these can't take one for this console's.
- **A controlled trial's session** has `id` and no whole print: its context starts at its window, and the print wasn't read then.
- **The whole print can't be told** (`why`): a file that can't be read or is over 512 KB (a registry, 4 MB), a setting said in two ways, or more than 100 that matter
  or 3000 of anything ("many": it'd take too much room in the history, or too long). The session is recorded all the same.

## What it says of the player

Nothing: `sid` is random; the launch is a hash that no other console nor boot repeats; the marks are ten figures of a hash, with no name, path nor value. They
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
