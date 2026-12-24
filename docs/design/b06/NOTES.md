# Block 06 · Where what's known of an entry is kept, and how it's told apart from it

**Status: built and tried apart. Nothing in the plugin calls it, and nothing is kept.** `py_modules/advisor/noted.py`, pure: it's given entries and notes, and gives back others.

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

## Tried

`tests/test_noted.py`, on made-up games: there and back, whole and with any part missing; entries and notes of any shape; older entries, and one that an older version wrote over; settings called as the notes are. The notes that `transition.moved()` gives
in real lives, none lost. Lives where they're only in the file from one session to the next, a step undone to a value of here among them: it's decided the same, and as much is known at each step, as by who never let go of them. And `main.py`'s own `_withdraw_spend` and `_tune_inherit`, on what the
entry says and, to see that it matters, on the entry with the notes in it, where they do go over the others.

Not tried on a console, nor with real data.

## What it needs before it's connected

- `_update_tune` doing the four steps, and `_tune_get` and whoever else reads an entry working on what it says alone. `main.py`'s filters (`_sound`, `_no_generated`) go between 1 and 3.
- What `_update_tune` doesn't write today, for the entry is as it was, may have other notes: they'd have to be written.
- What an older version does with an entry that has them: it'd show them on its own panel, that doesn't filter; and taking an offer back it'd put the ones of before over the ones of now. Nothing false comes of that, for each is sealed with its value, but some is no longer known.
- An entry in a shortcut's custody, or one a migration copies, goes with them: they stay on the console.
