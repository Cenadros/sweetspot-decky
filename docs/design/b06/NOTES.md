# Block 06 · Where what's known of an entry is kept, and how it's told apart from it

**Status: nothing is noted nor kept.** `main.py` already reads `tune.json` by what its entries say alone ([below](#what-mainpy-does-already)); writing with notes waits for `transition.py`, that isn't connected. `py_modules/advisor/noted.py`, pure: it's given entries and notes, and gives
back others.

[TRANSITION](TRANSITION.md) gives what's known of an entry of `tune.json` each time something changes it. It's to be kept in the entry itself, so that it goes where the entry goes. But who works on an entry isn't to find it there:

- **`_withdraw_spend`** puts `unspent["was"]` back over the entry with all it has. Whose what there was before the offer was would go over whose everything is now, also what isn't of the offer, that would be nobody's from then on.
- **`_tune_inherit`** makes an estimate of another entry, and may bring its `unspent` whole, or what there was in it. An estimate isn't learned, and it'd say whose it is.

So the notes are **taken apart as the entry is read, and put together as it's kept**.

| | |
|---|---|
| `apart(entry)` | what it says, and its notes as `transition.moved()` takes them |
| `together(entry, notes)` | the entry with those notes, each where it goes, in the place of any it had |
| `plain(game)` | all the entries of a game by what they say alone: what an estimate is to be made of |

| Among the notes | In the entry |
|---|---|
| `origin`, `support` | the same |
| `check`: `origin`, `fresh` | `check["origin"]`, `check["fresh"]` |
| `unspent`: `origin` | `unspent["was"]["origin"]` |

- **There and back it's the same**, notes and entry, and what's given isn't touched. What an entry says is just what [EXITS](EXITS.md) lets out of it.
- **By where they are, never by their name wherever it is**: a game's own settings called `origin`, `support` or `fresh` stay in `gfx`, `mirrors` and the rest.
- **No place is made for a note**: the ones of a check or of an offer that the entry hasn't got are let go, and it says what it said.
- **It judges none.** One of a shape that no note has is let go, and so is any by those names where nobody puts it. Whether the others are worth anything is for `origin.py` and `support.py` to say: an older version may have written another value and left them there.

## How it'd go

1. `apart` of the entry in the file; `plain` of the game, for an estimate to be made of.
2. `main.py` works on what it says, as today: `step()`, `_withdraw_spend`, `_tune_inherit`, its filters.
3. `transition.moved()` with the notes, what there was and what there is. What an offer put back has the notes that `unspent` kept, and all the rest its own.
4. `together`, and that's what's written of that entry. **The others are written as they were read**, with theirs: `plain` is only for working out (`_sound`, `_with_estimate`), and the file goes whole. Written from it, all the rest would lose their notes.

## What `main.py` does already

- **What's read is without notes**: `_tune_get`, that what's recommended, shown and applied goes by, and what `_update_tune` makes an estimate of, use `plain`. It's a second barrier on the way out, before `outward.tune`: either of the two is enough.
- **The others are written as they were read**, with whatever is in them, as it did before: the game's other priorities, targets, screens, resolutions and chargers, and the other games. With nothing learned, or if it can't be written, the file is the one there was.

**The limit, with no `note` ([below](#writing-an-entry-with-its-notes)): the entry that's changed is worked on as it is, with what's noted in it.** Whose each thing is once it's changed is for `transition.py` to say. Without it, taking an offer back puts the notes of what there was over the ones of now, and what isn't of the offer is no longer known; leaving them
all as they were, as it does today with any other change, leaves some next to what they aren't of (a new limit with the note of the one before: its seal gives that away, unless the same value comes back some other way, and then the old note would be believed again; or none any more); and taking them out would lose them. So that way of writing is only [on the bench](#writing-an-entry-with-its-notes). An entry of another console at the very same place is replaced whole by what's learned here, as ever, and what was noted in it goes with what it was of. Nobody writes notes, so with any `tune.json` there is today, none of this is met, and it's learned just as before.

## Writing an entry with its notes

`_update_tune` takes a `note`, that **nobody in the plugin gives**: without it, nothing of this is looked at. With it, the entry that's changed is worked on by what it says alone, as the others are read; once `fn` is done, and before anything's written, `note(notes, said, was, now, answer)`
is asked for the notes it has now (`was` is what `fn` was given; if it changed nothing, what the entry said), and the entry is written with them: **under the same lock, in one write, or neither**. If working them out fails, nothing is written and it's raised, saying only of what kind it was: what it said may have a session's name, and it goes to the log.

- **It's written too when only the notes are others**: with eight votes alike and one more, the entry says just what it said, and whose the votes are isn't the same. When it was changed (`at`) stays.
- **The same value again isn't the first one's** (A → B → A). Decided again with nothing that proves it, it's nobody's; with sessions of here, it's of the last. That's so because B already had its own, or none: whose A was went when A did.
- **What's put back is another thing**: an offer taken back, or a step that didn't help, goes back to what was kept, and that's of the session that first learned it, for nothing's learned again. With what was kept lost, it's nobody's.
- **A write that failed leaves no trace.** The session that was lost is still in the history, and nobody noted it: if it could be one of the votes a later decision goes by, that one abstains. It's learned just the same, and the decision after, with all its sessions noted, is signed.
- **What isn't learned leaves no note.** If `fn` answers that it was of something else (`False`: another offer by then) and leaves the entry as it was, `note` isn't asked. Nor is it if `fn` changes nothing and there's no entry of its own there to go by (none, only an estimate, one that isn't understood or another console's): there's nothing to put a note in. Nor if what's learned can't be read, if its turn doesn't come, or for a session
  that wasn't let near it: the file is the one there was.
- **An entry that isn't understood vouches for nothing**: `note` is given none of its notes. They're worked out before the copy of the file that's kept first, so if that fails there's none.
- **Nor is a file that's damaged whole touched before there's something to write** (cut short, or not a list of games). With no `note` it's set aside as it's read, as ever. With one, it stays where it is, byte by byte, if the notes fail or nothing's learned. If there's
  something to write, it's copied first just as it was read, and if either write fails the file is the one there was and no copy is left (the write's own `tune.json.tmp` may be, as ever: the next one goes over it).
- **`note` takes no lock, nor asks what takes one**: it's called with the ones of the installs and of `tune.json` taken, in the order of who changes a shortcut's hands, and any other would be asked for out of turn. Who it is, the session's rows and `places` are gathered before the call.
- **If a shortcut changes hands in between, nothing is written.** Whoever calls says whose what it goes by was (`owner`, `_standing` from before it was read). `_update_tune` looks at it in its turn, with both locks taken, and neither another thread nor another process can change it from then to the write: if it's another game's by now, or that isn't known, neither `fn` nor `note` is asked, and the entry and
  its notes stay as they were. **Without `owner` nobody looks**: the other game's entry would be changed, with notes in the first one's name (the game is in their seal, so they wouldn't be believed). Every call in the plugin gives it, and whoever gives a `note` has to as well.

## Tried

`tests/test_noted.py`, on made-up games: there and back, whole and with any part missing; entries and notes of any shape; older entries, and one that an older version wrote over; settings called as the notes are. The notes that `transition.moved()` gives
in real lives, none lost. Lives where they're only in the file from one session to the next, a step undone to a value of here among them: it's decided the same, and as much is known at each step, as by who never let go of them. And `main.py`'s own `_withdraw_spend` and `_tune_inherit`, on what the
entry says and, to see that it matters, on the entry with the notes in it, where they do go over the others.

`tests/test_tune_plain.py`, on `main.py`'s own `_tune_get` and `_update_tune` with made-up files: what's read is what it'd be with none noted; lives where all the other entries have notes everywhere, and are as they were after each session; an offer taken back; the first time from an estimate of
each kind; an estimate that nothing changes; a disk that says no; and, on the bench, with `transition.py` taking the changed one's along, and what happens without it. `tests/test_notes_out.py`: each of the two barriers by itself and with neither; and `game_state` on an entry with all its notes in,
also where the bench puts some that `noted.py` has no place for (`check["support"]`, `unspent["was"]["support"]`): none of it's told, the file keeps them, and that's all that `noted.py` would let go of. The bench puts there what it also has in the entry's own `support`; a note that were only there would be lost, and nobody gives one: `transition.py` doesn't.

`tests/test_tune_together.py`, with `transition.py` as the `note`: whole lives on each kind of game, where the file has at each step just the notes that are worked out apart, the entries say what they say with nobody noting, and the others are as they were; a value that comes back, with nothing that proves it,
with new evidence, and put back; eight votes alike and one more; a disk that says no at each kind of change; what's learned of a game when the data are another's by now; and a session that's left out, that says nothing, or that finds another offer, one that isn't understood or a file that can't be read, as it's to note one in place, vote or take it back: none is in the file, nor told to the
panel, the list, a notice or the log.

`tests/test_notes_back.py`: the version that notes, an earlier one and the one that notes again, the earlier one reading and writing the entry as it did ([below](#going-back-to-an-earlier-version)). `tests/test_notes_last.py`: [going by the last session too](#going-by-the-last-session-too).

Not tried on a console, nor with real data.

## Going back to an earlier version

There are two kinds, and they don't do the same:

- **v0.1.6, the released one, neither shows nor changes these entries or their notes, with the file whole.** It knows an entry by its FPS stop alone, so it doesn't find one that also says the screen, the resolution and the charger, and it writes the file with those as they were. What was known still is. But:
  - a file it can't read is an empty one to it: as it learns, it writes over it and **all that was learned goes**, with no copy left. It was so before there were notes;
  - its sessions go to the same history, with no name. They're no vote of these entries; but the history keeps thirty, and once they push out one that's noted, what's decided with it isn't signed;
  - what it learns, under the stop alone, is an estimate for today's, at that target or a lower one, where there's nothing learned that goes before it.
- **The builds in between, never released** (block 03 on, until `plain` and `outward.tune`), read and write these very entries with all they have in them.

What's tried is how each reads and writes the entry, as it was in v0.1.6 and in `d4f0d8a`; **the rest is today's code**. That build asked fewer questions before voting or taking an offer back, so it may leave more behind than is seen here. The other releases, v0.1.2 to v0.1.5, and the builds before `d4f0d8a` weren't tried.

| With one of those builds in between | What happens, with the notes in the entry |
|---|---|
| A value goes and comes back, A → B → A | **It's taken for the first one's.** Its seal is right, for it's the same value. Nobody here decided the last A, and it's said to be known; what's decided from it is signed too |
| Its panel, given what it reads | **It's given the notes**: names of sessions, and seals |
| It takes an offer back | What it puts back is known, and rightly. What isn't of the offer no longer is. In what was tried, nothing's known that wasn't |
| It makes an offer, and this one takes it back | Nobody's |
| A vote goes, and another just like it is there | The note left is of the first one's session. What's decided with it isn't signed, but **only because the history has the sessions in between** and nobody noted them. It would be if theirs had never been written and the first one's were there; not as the history's cut, the oldest first |
| It ends a check, or starts another | The old notes stay and are of another check: nothing's signed with them |
| The game's updated | Votes and looks start over, and each says its build. **A value stays known, as it does with nobody in between**: known is that it was learned here, not that it holds in this build of the game |

Updated and put back (build 1 → 2 → 1) is as a vote that goes and comes back.

### The protection that's proposed

A provisional proposal: it's only on the bench (`Apart`, in that test), and nothing of it is in the plugin.

- **The notes in a file of their own**, that earlier versions don't know. `tune.json` has none, so they neither show them nor move them.
- **An entry's notes go by a print of the whole entry as it was written**, `at` included. If it says anything else, somebody else wrote it: it has no notes, and it's learned the same. **The other way round it isn't so**: that it says the same doesn't prove that nobody touched it ([below](#what-a-print-doesnt-tell)).
- **They're written first, with the ones the entry had**, each by its print, in the same turn. Whichever of the two entries `tune.json` ends up with, it finds its own. If they can't be written, neither is the entry.

On the bench it knows just as much, step by step, as with the notes in the entry when nobody comes in between; and of an entry that an earlier build left saying something else, nothing. It's stricter: an offer that one took back is no longer known either.

A print kept in the entry itself would do as much for the values, but not for what that build's panel is given. So it's the lesser one.

### What a print doesn't tell

It protects from an entry that **was left different**, and not from one that was gone through and is the same again. By itself it can't tell these from one nobody touched, and the notes of before are found again:

- **The very same entry put back whole**, `at` and all, after an earlier build went on with it: a copy of `tune.json`, say. What's decided next is signed just the same. That the version that notes read it in between changes nothing; if it wrote, the ones of before are no longer kept, and nothing's known.
- **A session that leaves the entry as it was.** With eight votes alike and one more, the earlier build has nothing to write. The last vote is its session's, and the eight notes go on being the ones of before. Nothing has to be put back for that. (What a decision that went by those votes would be isn't tried.)
- **A → B → A written in the very same second**: `at` is all that tells them apart.

In the first the values are the ones that were learned here, and what's lost is that others came after. In the second a note is of a vote that's gone. To tell them it takes something that goes on by itself outside the entry.

### Going by the last session too

Tried on the bench (`tests/test_notes_last.py`), and nowhere else: next to the notes, which was the last session of the game's history as they were written. One after it that nobody here closed says that somebody else was there. A session goes by its name; one with none, by a print of all it says.

**It tells the ninth vote, the entry put back and the same second**, as long as the history has those sessions. How it's asked decides what it costs. Fourteen cases where the entry is the very same and others learned here since (or we did, and it's the one of before), and seventeen where nobody did:

| Notes hold if | Stale, let through (of 14) | Good, thrown away (of 17) |
|---|---|---|
| The entry says the same (the print alone) | 14 | 0 |
| ...and there's no session after the last one | 2 | 13 |
| ...the last one being moved on at each close of ours | 2 | 10 |
| **...and letting through the ones that say they're of another entry** | **2** | **8** |
| ...and the ones that don't say how they were played | 3 | 7 |

They're cases, each counted once, and not how often each happens. In whole lives with nobody else, playing elsewhere or a session that says nothing in between, the second loses notes in 37 of 38 steps, and those that move the last one on, in none.

The fourth is the one proposed, provisionally. Moved on means that, as a session's filed, each entry of the game whose notes hold takes it as its last; one whose notes don't hold isn't healed by it. The last way lets v0.1.6 play with nothing lost (its rows are made by hand here, as it writes them), as long as the last one is still in the history: a session that doesn't say how it was played teaches neither `d4f0d8a` nor today's. But a row that has lost that looks the same as one of those.

**What the fourth still throws away for nothing:**

- the earlier build plays here and its session says nothing (no reading of the GPU, say);
- v0.1.6 plays, once or thirty times: its sessions have no name nor say where;
- the history is lost, can't be read, is set aside as damaged, or no longer has the last one. It's not known, so it abstains, and playing on doesn't bring them back;
- a close of ours is cut between the history and the notes, having played here.

Nothing that was learned is lost with them, only whose it is: it's known again if it's decided again, and what's settled may go long without that.

**What can't be told by any of them:**

- **The entry and the history put back together**: the same as nobody having been there. What's decided next is signed.
- **The entry put back, and those sessions not in the history**: never written (it's learned from them all the same), taken out of it, or lost as two backends close at once, if the history is written with no turn among processes.
- The earlier build accepts an offer, with no session, and the entry is put back. Nobody learned anything, so nothing's wrong with it.

A mark outside both files would only move it: put back with them, it'd say the same.

### What has to be designed before it's built

- A value learned in another build of the game stays known, as today: whether that has to end is for who asks to decide, by `build`.
- **Going by the last session**: each close writes the notes' file too, also when nothing's learned. The history and the notes have to be written in one turn among processes, fitted into the order of the locks, or a close may be cut in between. A session may be filed later than its close, if it had to wait: the last one is moved on when it's really filed, in that same turn. A migration or a copy that changes the rows changes the print of those with no name. And three rules, when in doubt somebody was there:
  - the session being closed is told by its own name, and only once it's filed. The last one of the history may be another's (the bench has it);
  - with the history unreadable as the notes are written, their last one is one that never holds, and not "none yet" (not tried);
  - a row that isn't understood counts as somebody's of here (not tried). One damaged just in where it was played may still pass for another entry's.
- **The file has to go with the game** as a shortcut changes hands (the print doesn't say which game, way or console it's of: only the seals do), be in the copies a migration makes, lose the entries that `tune.json` no longer has, and say nothing when it's damaged. It's written in `tune.json`'s own turn, that other processes wait for.
- **Whoever writes an entry has to give its notes**, and not only who learns: with an offer noted as in place, or taken back, the print is another, and the entry would have none.
- **It has names of sessions**: it isn't to go out, in a report or anywhere else.
- `noted.PLACES`, and `_update_tune`'s `note`, that today puts them together in the entry, would change.

## What it needs before it's connected

- Who calls `_update_tune` giving it a `note`, **and the `owner` with it**, with what `transition.moved()` asks for: the event, `said`, the session's row, already in the history, and `places`. If the working out of the notes fails, what was learned isn't written either: it has to be decided if that's what's wanted.
- The protection for going back to an earlier version ([above](#going-back-to-an-earlier-version)), decided and built. Without it, what an earlier build of ours decides may be taken for known here.
- An entry in a shortcut's custody, or one a migration copies, goes with them: they stay on the console.
