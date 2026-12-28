# Block 06 · What's known of an entry once something changes it

**Status: built and tried apart. Nothing in the plugin calls it, and nothing is kept, shown nor sent.** `py_modules/advisor/transition.py`, pure: it's given what there was and what there is, and gives back notes.

[ORIGIN](ORIGIN.md) says how a value is signed, [SUPPORT](SUPPORT.md) whether what a decision went by proves anything, and [DECISION](DECISION.md) what was decided. How they go together, each time an entry changes, was only written
in the tests' bench. `moved()` is that, in one place, so that whoever connects it later has one thing to call.

`moved(notes, before, was, now, who, event, said, row, rows, places, aside)` → `{"notes", "credited", "why"}`

| | |
|---|---|
| `notes` | the ones the entry had, as this gave them: `origin`, `support`, `check` (`origin`, `fresh`) and `unspent` (`origin`), each only if there's any |
| `before`, `was`, `now` | the entry in the file, as `main.py` worked on it (its filters gone through, or an estimate) and as it's left |
| `event` | `session`: one played it, and `said` has what it decided, if anything. `back`: an offer nobody applied was taken back. `other`: anything else |
| `credited`, `why` | whether what the session decided is signed as its own (none: it decided nothing), and what was missing if it isn't |

- **It has no say in what's learned**: it gives back no entry. Today's learning decides the same with it and without it.
- **A value is signed only if all it was decided with is known to be of here**: its votes or its looks, each a session that's in the history and proves something; the step that was being checked; and the value it was taken from. If not, it's learned
  all the same and it's nobody's. `why` is the first thing missing: one of `support.py`'s words, `together` (each is fine, and they aren't what the decision goes by), `said`, `step` or `taken`.
- **What's said has to be what such a decision leaves, whole and once, and the entry has to have it**: which way it went (`dir`, `new`), the votes gone, each setting where it says it moved it, the limit it was lowered from, and what it was taken from if that kind is taken from
  something. If not (`why` is `said`: it wasn't written, or it isn't told right), nothing of it is signed. Of the watts, the entry has to have
  **the very figure the decision says** (`watts`), and one that can be; missing, different or impossible, on either side, and nothing's signed. Going back, it's also the last one of
  `lowered`; down, under the limit it was played at and not under the floor there was; up, over that limit. Within that it's `main.py`'s word: with another good figure put in both sides nobody could tell, for how big a step is and how far a console goes aren't given.
- **What's put back has the notes it was kept with**, known or not: of a step, in `check`; of an offer, in `unspent`. With those lost, or an older entry that had none, it isn't known, though a session of here put it back.
- **A raise that goes back and isn't the last one** ([APPLIED](APPLIED.md#a-step-up)) is signed only if it's shown why it was that one: all that was raised after it couldn't go back, for the game writes some of it, by `aside` and where each is written (`places`), or all of it was the player's, and it was seen being raised here, with what went along; it
  was in place as it was played; nothing else is gone from the row; and it's known who raised it, by its own place in the row and not the last's. Nor is any signed, the last one included, if by `aside` all that went back was the player's: a part of a group that's free does go back. What moved is told once each and as the entry had it, something free did change, and `no_raise` is the one there was with that key at its end. A row with anything that isn't a setting's key (one that's blank isn't), before or after, or that isn't the one there was without that raise, shows nothing, and neither does an `aside` that hasn't both its fields as they should be, nor `mirrors` of another shape: it abstains, though it's the last. So it does if the game writes anything and `places` doesn't say, whole, where what goes back is written: its second place may have another name. Without `aside`, or with anything after it that isn't told to be out of the way, it abstains (`said`): what goes back is learned all the same, and it's nobody's.
  There may be other reasons why the plugin passed over one (it can't write it, it's at a value nobody knows): nothing tells them, so with those it abstains too. What the game writes isn't written back: told so of any that would go back, the whole step isn't signed, though it's the last. That's asked by the key, in whatever file: with one of the same name that Optimize doesn't write for this priority, the plugin does write it back and it isn't signed. What went along with a raise, the one that goes back or a later one, is what was noted as it was raised, and not what goes along now, if the profile was made again since. Of the one that goes back, a companion that the game writes leaves it unsigned, and so does one that has no place any more, if the game writes anything.
- **Any other step is signed only if it was Optimize's**, by the same `aside`: up, down, or the one a check ends with, passed or undone. With any of it the player's, or written by the game, it's `said`. `_learn_from` did three of those till they were mended, and notes from then may still have them ([APPLIED](APPLIED.md#a-step-down-that-optimize-doesnt-write)): one by itself that the game writes is said to
  go down, and is never written; its check goes on if the game takes it over after the step; and a check from before the ones that say `rest` goes on though the player has set that setting since. If they set another value, the looks already tell (`together`); at the very value of the step, only `aside` does. The game's is asked by the key too, in whatever file, as going back. A setting that `places` doesn't have isn't written yet for this priority, and goes by its key; one that it has
  and doesn't say whole isn't signed, nor is any without `places`, if anything is the player's or the game's. Without `aside`, it's as it was. What's decided later with votes of its own, like the watts, is signed as ever: none of it goes by that check.
- **`fresh`**: the settings of a step that the entry said nothing of before it. As the step is undone it's that session that gives them a value, and it's signed as its own. It's noted as the check starts, sealed with that very check, the setting, the game,
  the way of playing and the console, and by one of the two sessions its step came from: another check's, or another installation's, says nothing.
- **A session that turns out to be a part of another** loses what it had signed once the history says so. One that's no longer in the history can't be asked: what was signed with it there stays, and nothing new is decided with it.
- **With another installation's mark** nothing stands and nothing is thrown away: with its own back, it's all known again.

## Tried

`tests/test_transition.py`, on made-up games, with the real backend deciding and the notes going out as JSON and back each time:

- **All the lives of the origins' bench**, with its own notes and its own answer beside: it never knows what the bench doesn't, and with all the sessions in the history, and what `main.py` says as it says it, it knows as much, and of the same session. Each kind of decision was signed some time, and all but `checked` refused some time.
- One by one: from nothing, on each kind of file; a step undone to nothing, to an unknown value and to one learned here; an offer taken back, whole, in part and from before it kept anything; older entries in each shape; settings that go along, also called `origin`
  and `support`; another installation half way through a check; votes cut at eight, by hand, or whose session is no longer in the history; a launch in two parts.
- With notes missing here and there it never knows more. With those of another game, way of playing or console, nothing. With junk in any one place it answers; in its notes, what there was, what's said, the session or the places, it signs nothing it wouldn't have.
- Each kind of decision with something of what's said missing, false or twice, or not written: it isn't signed.
- The same sessions with it looking and not: what's learned, the history, the panel and the game's file are the same.

`tests/test_notes_out.py`: these notes put in `tune.json`, each in its place, as games are learned. No name nor seal in any of the answers it asks for, the events or the log, and all of it, what's learned included, as with none; and with a way out that takes nothing out, or forgets any one of those places, it's told.

Not tried on a console, nor with real data.

## What it needs before it's connected

- `aside`, `{"fixed", "by_the_game"}`, both, lists or sets, empty if there are none: the keys that were the player's (`mine`) and, as `file::key`, the ones the game writes by itself (`by_the_game`), as `_learn_from` had them as it decided. Neither the entry nor `said` has them, and read later they may be others. One without its file, as the first builds of 2026-12-16 noted them, makes it abstain: `_learn_from` goes by none of those, so they're to be left out.
- A place for the notes: `origin` and `support` in the entry, `check["origin"]`, `check["fresh"]` and `unspent["was"]["origin"]`. That's where [EXITS](EXITS.md) takes them out as they leave, and with the notes of real learning put there none of them does (`tests/test_notes_out.py`). Nobody keeps them yet. They go **in the place of the ones there were**, not on top of them: one that's no longer given is no longer so.
- `_update_tune` giving it the entry before its filters, after them and **as it was really written**, the event, and `said` whole; the session's own row, already in the history as it's asked; and `places`, where each setting is written, by this priority's files as they were when it was decided, with the second places under the group's own key: without it no check that ends is ever signed, nor any raise that goes back if the game writes anything.
- Not calling it, or saying `{}`, for a session that taught nothing: with nobody saying whether it voted (`None`), a full list of votes stops being known.
- `_tune_inherit` and `_withdraw_spend` put `unspent["was"]` back over the entry with all it has: if its notes are in it, they'd go over the entry's own. With a `note`, `_update_tune` takes them apart first.
- Notes to be written also when the entry is left as it was: with eight votes alike, theirs do move: `_update_tune` does it when it's given a `note` ([NOTES](NOTES.md)), and nobody gives it yet.
