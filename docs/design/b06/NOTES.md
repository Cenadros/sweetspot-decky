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

`tests/test_notes_back.py`: the version that notes, an earlier one and the one that notes again, each earlier one with its own code as it was written ([below](#going-back-to-an-earlier-version)).

Not tried on a console, nor with real data.

## Going back to an earlier version

There are two kinds, and they don't do the same:

- **v0.1.6, the released one, does no harm.** It knows an entry by its FPS stop alone, so it doesn't find one that also says the screen, the resolution and the charger. It shows no notes, and writes the file with those entries as they were. Back again, all that was known is. The other releases there are (v0.1.2 to v0.1.5) weren't tried.
- **The builds in between, never released** (block 03 on, until `plain` and `outward.tune`), read and write these very entries with all they have in them.

| With one of those builds in between | What happens, with the notes in the entry |
|---|---|
| A value goes and comes back, A → B → A | **It's taken for the first one's.** Its seal is right, for it's the same value. Nobody here decided the last A, and it's said to be known; what's decided from it is signed too |
| Its panel, given what it reads | **It's given the notes**: names of sessions, and seals |
| It takes an offer back | What it puts back is known, and rightly. What isn't of the offer no longer is: less than there was, never more |
| It makes an offer, and this one takes it back | Nobody's |
| A vote goes, and another just like it is there | The note left is of the first one's session. What's decided with it isn't signed, but **only because the history has the sessions in between** and nobody noted them. Without them there, it would be |
| It ends a check, or starts another | The old notes stay and are of another check: nothing's signed with them |
| The game's updated | Votes and looks start over, and each says its build. **A value stays known, as it does with nobody in between**: known is that it was learned here, not that it holds in this build of the game |

Updated and put back (build 1 → 2 → 1) is as a vote that goes and comes back.

### The protection that's proposed

A provisional proposal: it's only on the bench (`Apart`, in that test), and nothing of it is in the plugin.

- **The notes in a file of their own**, that earlier versions don't know. `tune.json` has none, so they neither show them nor move them.
- **An entry's notes go by a print of the whole entry as it was written**, `at` included. If it says anything else by now, somebody else wrote it: it has no notes, and it's learned the same.
- **They're written first, with the ones the entry had**, each by its print, in the same turn. Whichever of the two entries `tune.json` ends up with, it finds its own. If they can't be written, neither is the entry.

On the bench it knows just as much, step by step, as with the notes in the entry when nobody comes in between; and after an earlier build, nothing that one touched. It's stricter: an offer that one took back is no longer known either.

A print kept in the entry itself would do for the values and the votes, but not for what that build's panel is given. So it's the lesser one.

What it doesn't settle:

- **Two entries that say the same in the same second** can't be told apart. It'd take the clock put back to that very second.
- A value learned in another build of the game, as today: whether that has to end is for who asks to decide, by `build`.
- **To be designed before it's built**: the file has to go with the game as a shortcut changes hands, be in the copies a migration makes, lose the entries that `tune.json` no longer has, and say nothing when it's damaged. `noted.PLACES`, and `_update_tune`'s `note`, that today puts them together in the entry, would change.

## What it needs before it's connected

- Who calls `_update_tune` giving it a `note`, **and the `owner` with it**, with what `transition.moved()` asks for: the event, `said`, the session's row, already in the history, and `places`. If the working out of the notes fails, what was learned isn't written either: it has to be decided if that's what's wanted.
- The protection for going back to an earlier version ([below](#going-back-to-an-earlier-version)), decided and built. Without it, what an earlier build of ours decides may be taken for known here.
- An entry in a shortcut's custody, or one a migration copies, goes with them: they stay on the console.
