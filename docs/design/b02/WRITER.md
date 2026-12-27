# What Optimize writes, whole: one file by two paths, and Unreal's second place

A correction of blocks 00B (the files' integrity) and 02 (nothing said to be done that isn't). No screen changes. It goes by what the files are, never by
a game: made-up games only, `tests/test_writer.py`. Not tried on a console.

## Two paths that lead to one file

A priority's entries say their file by a path. Two of them may end in one file: through a linked folder, a link to the file, or two names of it
(hard links). `apply_graphics` worked out each path's contents apart, from the same text:

| | Before | Now |
|---|---|---|
| a linked folder | both used one temporary file: the write failed half way and was undone. The player read "The settings file couldn't be written" | refused before the copy and the write, and it says why |
| a link to the file, or another name of it | **it said it went well**: one of the changes was lost, and the link was replaced by a file | the same |

- **`filesafe.one_file`** tells it: by the disk's own number for each file, links followed; one that isn't there yet, by its path with its links followed. Two ways
  of writing one path (`{user}`, `{prefix}`) were already one, and go on being.
- **Refused as `same_file`**, with `rolled_back`: kept as the game's incomplete application, as any other failure that needs the player.
- **Again as it's written** (`filesafe.preflight` and `commit`): a folder may become a link meanwhile. Nothing is left half done.
- **Restore is never closed for it.** An earlier copy may name one file twice. If both parts hold the same, the file goes back once, to the file
  itself; if they don't, none is chosen, the files stay and so does the copy. A folder that leads elsewhere since the copy was
  made is refused as before (`outside`), and restoring works again once it's back. A journal left half way by an earlier version, with both paths, is undone.

## A path that is a link

Found on the way, in 00B's own guarantees: with the settings file being a link, Optimize put a file in the link's place, the game's own stayed as it
was, and **Restore then refused to go back**, for the path no longer led where the copy said.

- **The link is never replaced.** What's written is the file it leads to, within the game's folders as always (`_target_ok`).
- **What it leads to is taken before it's checked** (`filesafe.landings`), with every link followed, its folders' and its prefix's too; asked for again
  right before writing; and noted in the journal. **It's written and put back by that very name, with no link left in it**: a link turned at any moment
  takes nothing with it. Turned before the write, it's `outside`, with nothing written nor kept.
- **What can't be put back isn't said to be undone**: a path that leads elsewhere is a failure, and the copy stays.
- **Led elsewhere since the copy, or nowhere**: Restore touches neither the link, what it leads to now, the game's other files, nor the copy, though the
  other file holds the very text SweetSpot wrote or the copy's. Led back, it can be restored. The same with a folder or the whole prefix (below).
- **An operation cut short is judged the same way.** `_recover` looked for what the copy had noted of each file and didn't find it, for that copy isn't
  confirmed yet: it judged by today's path alone. It reads it now. If any of its files can't be shown to be the one it was, none is put back, the
  journal is set aside and the copy becomes one Restore can go back to. `filesafe` by itself doesn't write through a link that leads elsewhere either.
- **Two copies of one file that don't agree**, or two paths that were one file and aren't now: nobody knows which is right, and none is touched.

- **Learning the presets** writes and puts back the game's file by its own way, and does the same. The original it keeps isn't let go for the date of another file.

**What stays closed**: a copy an earlier version took through a link, and whose link it replaced. The path isn't the one it was, so it can't be shown
to be the same file, and Restore goes on refusing it. The copy is kept. The same if its
operation was cut short, and if it's the game that puts a file in the link's place as it saves. Hard links are still parted as one is written, as before: each name
ends with the right contents, and they're no longer one file.

## A game's folder that leads somewhere else

A provisional design decision, taken under delegated supervision (Dec 23): **that a file holds the same isn't a proof that its folder was moved**. Another
install may have the very same settings. It takes something of the install, and of the way to the file:

| | Restore, that's asked for | An operation cut short, that nobody asks for |
|---|---|---|
| it leads where it led | yes | yes |
| the same folder, renamed or moved within its drive | yes: its inodes agree and one of them hasn't changed since | no: it's never taken to a new place. The copy stays, for Restore |
| copied to another drive, the first one gone | once Steam has opened the game there (a session), the file is the one SweetSpot knows, and the way inside is the same | no |
| the same contents and nothing else, or with the first one still there | no, and it says why. The copy stays | no |

Optimize goes by the same: it doesn't write there till the folder is shown to be the game's.

**A session counts for where the game was opened**: a minute at least, with its folder leading to the very same one as it was opened and as it was
closed. A link turned while it's played says nothing, nor does a game that was already open when the plugin was loaded,
nor another folder put later by that very name. A prefix that Proton makes in the new place while it's played counts from the next session. Once it has been opened
there and the copy still can't go back, it isn't sent to be opened again: it says that the file isn't the one, or that the first one is still there.

**Inodes alone show nothing.** A disk gives those of what was deleted to what's made afterwards: some of them, or all. Reproduced in main, made up: with
one of the two entries looked at the same, Restore and Optimize wrote another's file. Nor is more than half any better, for a folder may hold only one, nor
can half be refused, for writing the settings renews one of two. So one of them has to be **unchanged by the disk's own word** (`st_ctime`, `installs.marks`):

- nobody can set it, a copy with every date of its contents kept has its own, and what's inside a renamed folder keeps it. The contents' dates
  (`st_mtime`) aren't looked at: a copy brings them along;
- only on disks that note it by themselves (ext4, btrfs and the like). On a card in exFAT or a network folder it may be the contents' date, so there it isn't
  noted, and it takes a session. Nor does it say anything after a restart that gives the drive another number.
- A snapshot of a disk keeps all of it. Only the drive's number tells it from the folder it was taken of: with that one deleted and the number given
  to the snapshot after a restart, it'd be taken for it.

**What it costs.** A game that was really moved may have to be opened from Steam once before its copy goes back, and if it changes its settings then, that
copy isn't restored by SweetSpot: with its owner or its permissions changed all along (`chown -R`) while it was renamed, copied to another drive, or renamed with a copy
of an earlier version, that didn't note any of this. A copy from before `where` was noted doesn't go through a link made since, as ever. In all of
them the copy is kept.

**What's left**: for an instant between the last look and the removal of a file an operation had created, a folder put behind a link would take it to
another's with that very name. A folder renamed while its temporary file was in it keeps that file.

## The temporary files

A file's new contents are written next to it first, and take its place whole. The name was always the same (`.name.sweetspot-tmp`), opened without
looking and removed by it: one of somebody else's by that name was taken as the settings, and with a link there, **what it led to was written
and the settings became the link**. Reproduced, made up, with Optimize saying it went well.

- **Made with no name** (`O_TMPFILE`), noted in the journal, written, and only then given one that nobody has, of that operation's own. Where the disk
  can't, it's made with such a name only if nothing has it. Nothing there is ever opened, followed nor written over: it's refused (`write_failed`) and undone.
- **Known by what it is, never by its name** (`filesafe._is_own`): its drive, its inode and when it last changed by the disk's own word. The inode alone
  isn't enough, for the next file made may be given it; nor does holding the very same make up for it. What isn't known for sure stays.
- **Kept open while it's in use**, so its inode can't be another's. With no room to note it, nothing new is written, and what has to be put back is all the same.
- **Looked at again** before it takes a file's place and before it's removed, by Optimize, Restore, a rollback, a recovery, a journal that's set aside
  (`sweep`) and learning the presets, that notes it with the original it keeps.
- **What isn't noted stays**: those of earlier versions, whose journals said nothing of them, one that had no room to be noted, and any after a restart
  that gives the drive another number. They're hidden and small, and nothing reads them.
- **If the console goes off as one is being made, that one may stay**, for nobody could tell it from somebody else's later. One at the most, and only
  the one being made; an error with the plugin still running removes it, for it's kept open,
  unless it's the disk that won't. The settings go back all the same.

  And if its folder is given another name just before the cut, the one made there goes along with it and stays. (With the plugin still running it's
  removed there too: the folder is kept open.) A second cut, during the recovery, may leave another.

  | | Made with no name (Linux: ext4, btrfs) | With its name from the start (exFAT, NTFS, some network drives; macOS) |
  |---|---|---|
  | Before it's noted | goes by itself | **stays, empty** |
  | Noted, being written | goes by itself | **stays, whole or not** |
  | With its name, its last change not noted yet | **stays, whole** | (the same) |
  | Its last change noted | recovery removes it | recovery removes it |

  `tests/temps_made.py` tells it by the inode it was made with, so the tests take that very file and no other. `tests/test_named_temps.py` runs
  the writer's tests again as on a system with no `O_TMPFILE`, and in the CI the first run has to have it: both ways are gone through.

**What's left**: between the last look and the replacement, or the removal, there's an instant. A file put by that very name then takes the place of the settings: it's seen
right after, it isn't called right nor undone, what was put is left there, whatever it holds, by later recoveries too, and the copy stays. And if it's the folder that's made
to lead elsewhere in that very instant, and there's a file there by that random name, that one takes the place of its own neighbour: the same is said of it.

The ones in SweetSpot's own folder (its records, copies and journals) go on as they were: nobody else writes there.

## Unreal's second place for its quality groups

Some Unreal games say each group twice: `sg.ShadowQuality` and one of `CustomScalabilityGroupSettings[n]`. The second one follows the first. They were
put together by their label alone, whatever it was, and over what the player had set there.

- **They're a pair only when the label says which** (`_second_places`): both have one, that isn't blank; in the same file; and only one group and one
  second place have it. Any other setting with that label (`ResolutionScaling`, a share, next to a percentage) isn't its group.
- **What the player set stays**, in either place. Learning doesn't move the second place they set. And if what they set is the group, learning doesn't move
  its second place from under it.
- **With no pair, each goes on as its own entry says.** What's learned of the group is still written, and its second place isn't.

Where that value goes along, all by the same rule now:

| | |
|---|---|
| `_apply_tune` | what was learned |
| `_unreal_optimal` | what a priority starts from. What the player set goes on top of it afterwards |
| `_graphics_parts` | the pairs `candidates` moves together, to start from a lighter priority's |

Looked at, and left as they are: `_optimal_table` leaves the second places out of its table, so they aren't in what's learned as "also";
`_diff_rows` and `_menus` go by the label to show, and write nothing; `_start_lighter` writes what `candidates` gives, and what the player set goes on top.

**Not touched**: what the player sets for the group isn't taken to its second place, nor the other way round. In a game that works out one from the
other as it starts, setting only one may not be enough. The editor shows both. A group's entry that only comes from what was
learned (`_tune_entry`, for a profile that doesn't write it) may carry another label than its second place, and then they aren't a pair.

`prints.py`, that foretells what Optimize would write and isn't connected, follows the same rule.

## Two processes at once

Provisional design decisions, taken under delegated supervision. Decky can lose track of a backend and start another next to it; the old one goes idle
once it sees the new one, up to a minute later (`_yield_to_newer`), and only its watching ends.

- **What happened:** the second one took the first one's journal for a write cut short and undid it, while the first one went on to record it and say it was
  applied. The file held what it had before, with no copy and nothing waiting.
- **One turn for each game's copies and journal** (`filesafe.turn`), held by `_commit` from before its copy until it's recorded or undone, and by `_recover` all
  along. Whoever comes second waits, and then finds either nothing left halfway or a write that really was. It's the system's lock on the game's own
  folder of copies: it goes with its process, however that ends, and there's no file to make nor left.
- It's taken before the records' lock, never inside it, and only off the event loop. Whoever waits gives up after `TURN_WAIT` (a provisional figure), with
  nothing written: an Optimize or a Restore just asked for says so (`busy`), and one that was queued stays queued.
- **Whoever waits gives up sooner** if the game is opened meanwhile (nothing is written nor put back while it runs) or the shortcut opens another game now: it's
  asked about once a second, and again when its turn comes. The change of hands waits for that game's files, and whoever watches every game waits for it.
- **A shortcut's data don't change hands while another process has the turn:** what that one notes when it ends would be the next game's. It isn't waited for: it's done
  the next time the shortcut is looked at, and until then nothing is anybody's, as when there's no room. Of two processes that see the change
  at once, one does it and the other finds it done, and drops what it kept in memory of the first game (`_still_theirs`): how it
  watched its file, and what it was measured to draw.
- An Optimize asked for as the other process ends its own may be refused (`file_changed`): what it was worked out from isn't there any more.
- **Not covered:** a process of an earlier version, that doesn't ask for the turn; old copies removed after an Optimize, a Restore or a look (`_prune_backups`,
  `_prune_of`; the oldest one always stays, and a copy that's gone is refused before anything's written); and what a "Learn this game" run writes.
- **What's learned (`tune.json`) and what each game was measured to draw take turns too**, with whoever changes hands (`_tune_turn`, `_power_log_turn`): the lock on the settings folder. It's read, looked at whose it is, and written with that turn. Taken after the game's own and before
  any of the process's locks but the one its own threads take turns by. What's learned waits for it in a thread, with nothing held, and gives up after `TUNE_WAIT` (a provisional figure): that session teaches nothing, and nobody's told it did. `tests/test_tune_turns.py`, `tests/test_power_log.py`.
- **The history and what it proves (`sessions.json`, `evidence.json`) take that same turn** (`_history_turn`), from the read to the write. Before, each was written whole and by one temporary name, with only its own process's lock: a session another process filed in between was lost, of
  another game or of the same one, and a shortcut's data handed over then came back under its next game.
  - **A change of hands already has it**, so it can't come in between; and once it's this one's turn, it's looked at whose the data are (`_file_closed`): a session of the game before isn't kept, and the close ends there, as when that's seen earlier. Whose they are and whether they're halfway to another game come from one reading (`_whose_record`): if it fails, no session is left there: the one that's being closed is lost, and one that was waiting goes on waiting. With its note lost, the copies say whose they are, and one that can't be read isn't taken for nobody's: the game that's open isn't noted as their owner by that (`_owner(sure=True)`). A copy that's read but isn't as it's written is passed over for an older one, as before. While the newest one can't be read, that shortcut is left as it is and nothing is offered for it, also if it never can be again; the other games go on, their measured power too.
  - **The event loop doesn't wait for it.** A close asks once; if another process has it, or a thread of this one doesn't let go of it (`LOOP_LOCK_WAIT`), the rest of the close waits in a thread, up to `TUNE_WAIT`, though it has just been given up on. Whoever watches the games waits for that close, so meanwhile no other game is
    looked at, as when it's waited for to learn. What's learned from the session comes after, as always. Then `_INSTALLS_LOCK` and `_HISTORY_LOCK`, in the order of a change of hands.
  - **If it never comes, that session waits in memory** for the next close, of any game (`_file_waiting`): they go in in their order, the last `UNFILED` of them, each looked at again for whose it is. One that has waited goes by whose the data are, whatever the shortcut opens by then, and isn't dropped because that can't be told or they're changing hands (`_file_late`): it stays in its place, and the ones behind it of the same game and owner wait with it, for the last of the history has to be the last one played (of this process: what another one kept goes in when that one gets to it). Another game's don't. A close goes by what was said of its own session, whichever close got to file it; a player that starts over with other options makes it another game's; and one that can't be written for any other reason doesn't keep the rest waiting. All in twice `TUNE_WAIT` at most. The log says so, and what there was is as it was. It's learned from meanwhile, as when there's no room. A process that
    goes idle for a newer one asks once more. If the plugin stops before there's another close, it's lost; a close cancelled as it waits may leave its session filed, with nothing else done.
  - The two files aren't one write: killed between them, the session is in the history and not in what it proves, as before. Killed as it writes, its temporary file stays (`.sessions.json.<pid>.tmp`), and nobody reads it.
  - **Not covered:** a process of an earlier version. And two processes that both watch one game may each file its session: both stay, where one could be lost before.
  - `tests/test_history_turn.py`, with two processes, and without the turn as a control.
- **Each game's record (`<app id>.last.json`) takes turns as well** (`_last_turn`): the lock on the records' folder, after `_LAST_LOCK`. Before, two processes wrote through one temporary file, so that one could fail or leave the other's half; and what one wrote between
  the other's reading and its writing was lost: a target, a limit, what was queued, or a second game's record with the first one's.
  - **It's read, changed and written in one go** (`_change_last`), by what's there as the turn comes: a note that's added to others (limits, watts, suspicions) goes by those, and what nobody here knows stays. Whatever takes long or another lock is worked out before.
  - **Whoever has it doesn't wait for anything.** A thread waits up to `LAST_WAIT` with nothing held, so that this process's event loop never waits for it; the event loop, and whoever has other locks, up to `LAST_WAIT_LOOP` (provisional figures). If it doesn't come, nothing's written and it raises, as with no room.
    An Optimize that was queued takes it for `busy` and stays queued, and what's already done isn't said to have failed for a last note.
  - **An operation's records** are worked out in the turn, noted in the journal without it (a slow disk would keep the others waiting) and written in it if they're still what they were worked out from; if not, again, and after `RECORD_TRIES` all with the turn held. If it's undone, they go back to
    what they were then, not as the operation began, in their turn too (`filesafe.recover`'s `records`).
  - **A change of hands has it all along**, and whoever waited for it looks again at whose the record is: what was for the first game isn't written on the second one's.
    Whose it is is asked before working out what's to be written, and again in the turn (`_record_turn`). If it can't be told either time, nothing's written and it's an error (`NotKnown`; an order answers that it wasn't done, and what's queued goes on waiting): it's not the same as being nobody's yet, that's written. Nobody's before and
    a game's by then is another's as well. What's written halfway from one game to another is put aside as the change ends, as before. A Steam game's isn't asked.
    What's queued is its game's from before it's read until it's taken off or marked as waiting, also when it's tried again, and it's told, done or not, only if the shortcut is still that game: an old queue has no number of its own, and both games of a shortcut may have one for the same priority.
    An Optimize or a Restore asks as it begins and again with its files' turn, that a change of hands waits for: both games of a shortcut may keep their settings in the same place. A session goes by whose it was as it began; if that couldn't be read, a limit is set all the same and isn't noted.
  - **One that can't be read isn't an empty one**: nothing's written over it. A damaged one is kept whole under another name first.
  - **The look at each close** (`_check_graphics`) compares the files with nothing held, and notes what it saw in one turn, if the application is still the one it looked at: everything the record says of it, and not only when it was. If it was restored or applied again meanwhile, nothing's written nor told.
    What another process's look has already noted of the same application stays, and one application is counted once, whichever of them saw who changed it. It's told only if the shortcut is still that game: one that isn't told isn't told at a later close either, but what was counted stays. The record rebuilt from an old version's is written in the turn as well, if it wasn't restored or applied meanwhile. One that can't be seen to for now is tried again at the next start.
  - **A setting is the game's own if it's reset after two applications**, and each suspicion says in which one (`suspected_at`). One that can't be told (`at` is 0 in those rebuilt, or it isn't said) is never the second; and a suspicion from before this was noted waits for one more. `tests/test_check_once.py`.
  - **What's told at a close** (what's left of what was applied, that there's an improvement to try, and the notice of a first close) is told only if, right before, the shortcut is still the game that was closed; if that can't be told, it isn't. What was counted or learned stays.
    Everybody's marks are one file (`notices.json`), and every write of it goes by `_change_notices`: read, changed and written in the records' turn, on a thread, so that the event loop doesn't wait for another process.
    If they can't be read whole, they're never taken for none: nothing's written, and what's told once isn't told. A damaged one isn't set aside nor started again, that'd lose everybody's: those notices stop for good, until it's mended or removed by hand. What's told at every launch goes on. The mark is noted before it's told, and only whoever notes it tells it.
    What's told as a game opens (`_launch_tell`) is told only if, right before, it's still that very session, not being closed, and the shortcut still opens the game it began with. If not, the mark that launch put is taken off, before the next launch of the same game looks at them (they go one at a time): it has its own notice.
    The mark of a first close is taken off if the shortcut changed. It goes by the shortcut's id alone: the second game of a shortcut gets no such notice if the first one had it. `tests/test_first_close.py`.
  - Not covered: an earlier version's process, that takes no turns (it no longer trips over this one's temporary file); what's kept next to it (`<app id>.json`, `<app id>.op.json`) when it isn't an operation that writes it; and the limit SweetSpot's helper and SteamOS Manager go by (`native_tdp`), that's every game's: a power limit is kept there and asked of Steam in separate steps.
    `tests/test_last_record.py`.
- `tests/test_two_backends.py`: two real processes over made-up files, stopped at each step, also with the one that writes killed there.
