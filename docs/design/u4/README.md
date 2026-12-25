# U4 · Finding native and external games' settings without the author's IDs

Design, written before the code. Backend only: no new screen, button or state. A search that finds nothing or can't
tell two files apart ends as it does today (nothing is written).

Points marked (R) were changed after the blind reviews and the owner's review of c1c802d; `tests/test_installs.py` has a case for each.

## 1. Which install this is

| Install | Install folder | Platform |
|---|---|---|
| Steam game | its app manifest | the programs in the folder, read by their header: ELF = `native`, PE `.exe` = `windows`, otherwise unknown |
| Non-Steam shortcut | the folder of the program it opens (`shortcuts.vdf`), only if everything says it is that game's own | the header of that program |

A Windows program next to a Linux one of the same name (`Game.exe`, `Game.bin.x86_64`: .NET games) is a native build (R).

A shortcut's folder is used only when it is **named as the program or the shortcut** (R), and never when the program
isn't ELF or PE (scripts, launch commands), the folder is a container (home, Games, Downloads, bin...) or hidden, it is
in a Steam library, it holds another program at any depth looked at or a folder made to hold games (`games`,
`roms`, `steamapps`...): a store's or an emulator's folder (R), or another shortcut opens a program in it, the same one included (an emulator with two games) (R). Two Steam accounts that
disagree about a shortcut's program: no folder.

Playing settles the platform, whatever the programs look like (R): Proton always creates the prefix, so a game played
for a minute or more that still has none is native, and that is remembered (`installs.json`) (R). Before that, only the
places the index names are looked at. A game that later has a prefix is judged again.

## 2. Where a native game's settings are looked for

Its install folder and, by exact name (letters and digits only), these folders. The home folder is never walked.

- `~/.config/<name>`, `~/.local/share/<name>`, `~/.<name>`
- Unreal: `~/.config/Epic/<name>`; Godot: `~/.local/share/godot/app_userdata/<name>`
- Unity: `~/.config/unity3d/<company>/<product>`, both read from the game's own `app.info`
- the places the settings index knows for that game, also in visible folders or directly in the home folder (R), and
  Steam's `userdata/<account>/<app id>` for its own app id

`<name>` is the manifest's name or folder, or the Unreal project's. A program's own name is never used (R): it is often
its engine's or a tool's (love, dosbox), and leads to that program's folder. Generic names (game, launcher,
start...) identify nothing. If another install that may be native answers to the same name, those folders are not used:
they can't be told apart.

A Windows game never gets a native folder, and one that was never opened is not searched: what its folder has then are
the files it ships.

## 3. What is never taken

- templates, defaults and backups (00B), and now files in a saves folder or named as a save, unless the index names
  that exact file (not just its folder) (R). Learn takes one only when nothing else changed and its name says settings;
- links that leave the folder being searched, or a game's folder that is itself a link in the home folder;
- two files nothing tells apart (00B's rule, now with native folders too).

The same selection (`_search_scope`) is used when the game is looked at, opened, closed, and in Learn.

### Before writing (R)

Every write (Optimize, Restore, an interrupted write's recovery, learning the game's presets) goes through one check,
`_target_ok`: the file is in this install's prefix, install folder or own folder in the home folder, and no link takes
it out of there or into another install's folder.

**Where a copy goes back.** Each copy records, for every file, the folder it was in, where that folder really led, the
file's path inside it, the inodes on the way and the digests of what the copy holds and what was written. If the folder
leads elsewhere now (a link in its place), a name shows nothing, and neither does the same program: the file must be on
the same inodes, with something of them unchanged since by the disk's own word (moved within its drive), or hold what
SweetSpot knows in a folder where Steam has opened the game (copied to another drive). What it holds isn't enough by itself, nor are
the inodes: [b02/WRITER.md](../b02/WRITER.md). Otherwise Restore
refuses and the copy stays. A file in the home folder whose folder name another install now answers to must also hold
what SweetSpot knows. Copies from earlier versions recorded nothing: they go back where their path says, and through a
link only if the link is older than the copy or the system's own (SteamOS makes a card's old path again at each start).

**Where Optimize writes.** The first time a game is looked at, where its install folder and its prefix lead is
remembered. If a link takes one elsewhere later, it isn't searched or written until something shows it's still the
game's: the same inodes, unchanged since, or a session of a minute there, since Steam opens the game in
those folders. A settings file SweetSpot knows doesn't: another game's may be the same. The same programs aren't enough: two games may ship one engine. What was known isn't forgotten
meanwhile, and the game still counts as one with a prefix. A folder Steam's own manifest names, with no link, needs no
proof (a game moved to another library).

A linked folder is another install's when it is, holds or is inside a Steam game's folder or any prefix, or is the own
folder of another shortcut's program. A program in the home folder, at a card's root or inside this game's folder (a
mod's tool) says nothing.

### What lets a priority be written (R)

Optimize writes a priority's graphics with one of these, and `captured_at` or `engine_auto` in a profile's file are none of them:

| | Who says it |
|---|---|
| A checked profile | its `adapter_verified`, that has to be `true`: another word, or a number, isn't |
| The player's capture | what's kept of it here (`captures/`), for that priority |
| Values worked out from the game's own file | whoever works them out, each time the profile is loaded |
| Unreal's levels | the same: with a profile that says a level for each quality group (`settings`) and no settings of its own, checked or not, those levels and its resolution are what's worked out. They're Unreal's own keys. In a file that's right in Unreal's folder for a platform (`Windows`, `WindowsNoEditor`, `WindowsClient`, `WinGDK`, `Linux`, `LinuxNoEditor`, `LinuxClient`, and no other name) and has a setting of Unreal's inside one of its sections (`_truly_unreal`). Never because the profile says so, nor for its name, that's all a search goes by: a game with no profile is held to the same, and only a checked one that says its engine is believed. With one nobody checked, the section they go in, and what only some games have, are the ones the file has; with no section of its own, Unreal's |
| A proposal of the research | the player's own profile, kept as the research leaves it: every setting is of the file it was asked about |

- `captured_at`, `engine_auto` and the rest of what's worked out as a profile is loaded (what was learned, changed by the player or started from another priority) are taken out of the file's words first.
- What a priority that can't be written says isn't written by way of another: its option lists aren't taken as the game's scale (`_scales`, that `checked` opens), nor its entries as
  the ones of a learned setting (`_apply_tune`), nor two settings as one for having given them the same name (`_optimal_table`).
- A profile nobody checked doesn't say either that its file was seen in use (`method`, `observed`): what was found here does. Nor that it's Unreal's: the file does, looked at. Without the first, a template or a saved game isn't written: a proposal made on a file that was
  learned waits, after "Search again", for it to be learned again.
- It's looked at again right before writing, with the copy made: a capture that's gone meanwhile leaves nothing written, and no copy.
- A proposal written by hand in the player's own folder, just as the research would leave it, can't be told from one: it's theirs.

## 4. A bundled profile on a shortcut

A shortcut's ID changes with its name and program, so it isn't enough; neither is its name. A profile offers itself to
shortcuts with `"shortcut": {"executable": "...", "title": "..."}` and is used only when all of this holds:

1. the shortcut opens that program; or it opens another one (a store), the program is in the shortcut's own prefix,
   and the shortcut is named after the game or is the very one the profile was made for (R);
2. it's a Windows program (PE) and it isn't in a Steam library, links included (R): that is the Steam edition;
3. the settings file exists, reads in the profile's format, and has every key the profile writes, each with the same
   kind of value;
4. exactly one profile passes.

Otherwise the shortcut is searched like any unknown game. Steam games keep using their Steam ID. `adapter_verified`
isn't changed anywhere. Each install keeps its own prefix, records, sessions and copies, all by its own ID.

### When a shortcut opens another program (R)

Steam keeps the shortcut's ID, so what is kept under it belongs to the game before. All of it goes into a box of that
program (`other_programs/<app id>/<program>` in the plugin's data): copies, records, queued changes, captures, edits,
learned values, AI proposal, sessions and limits. If the shortcut opens that program again, its box comes back whole.

- It happens before anything else, in every method the panel calls about a game, when a game opens or closes, at start
  and before the list of games: a copy can't be listed or restored for the new game, not even by its stamp.
- It is recorded in steps, and finished on the next call if cut short. Until then nothing is written.
- A session open while the shortcut was changed is not kept for either game, and what that game saves on closing is
  still its own. An AI research in progress is stopped.
- What the shortcut stands for is **where its program's path really leads** and **what its target's own arguments and
  its launch options tell it to open**. A change in them is one of three things, and only digests are kept, never the
  text:

| Change | Examples | What happens |
|---|---|---|
| Names another game | the value of an option or variable that names one (`--game-id x`, `--exec "launch X"`, `GAME_ID=1`), an address, a file to open (a ROM, a `.jar`), a plain word right after the program | It changes hands, like a new program |
| Known to say nothing, in the exact form it's known | tuning variables by name (`PROTON_*`, `DXVK_*`, `MANGOHUD`...), wrappers with their own options (`gamescope -w 1280 --`, `gamemoderun`...), video options and as many numbers as each takes (`-w 1280`, `-dx11`), text output to a log or `/dev/null` | Nothing |
| **Anything else** | an option, variable, script or word SweetSpot doesn't know, another start folder | What it has stays, and whatever depends on which game it is **waits** |

  While it waits: Optimize, saving the settings as a preset, Learn, AI research and queued changes don't run, sessions
  aren't kept, and Restore only goes over the very content SweetSpot knows. It ends when the options are as they were,
  or when the player presses "Search now", which already existed: what was there is put away and it starts over with the
  current options. What waited goes on when the panel looks at the game again. An interrupted write waits too, instead
  of being given up. If nothing the player did, asked for or taught is kept, it just starts over. The lists of what says nothing only ever grow by things
  known to be harmless: a mistake there means asking, not writing.
- `shortcuts.vdf` is relied on only when every account's file is read whole: each record and the file itself closed,
  nothing after them, and not changed while it was read. Otherwise no shortcut's identity is known, whatever was read
  before: nothing is written, offered or moved, and native folders another shortcut could claim wait too. When a game
  opens or closes just then, Steam gets five seconds to finish writing it.
- What was read before never authorises anything by itself. The files are read again each time an identity is asked
  for, and compared by drive, inode, size, date, change time and content. Only working them out is spared while all of
  it is the same, which keeps the panel fast. The identity is asked again right before writing, once the copy is
  taken, and after waiting to see whether the game is open.
- What was started for one game never ends up in another's, even if the panel hands the data over meanwhile. A queued
  Optimize, a capture, Learn, preset learning and the end of a session note whose data it is when they start, and stop
  if it has changed. A queued Optimize refused for this stays queued with its game, and is tried once more in case
  Steam was just writing its file. An interrupted write and an original that preset learning still has to put back wait
  for their own game.
- Two accounts with the same program and options that only may name another game: it waits, also the first time, and
  "Search now" says it's one game.
- Two Steam accounts that give the ID different programs or games: whose it is isn't known. What it had is put away
  like in any change, nothing is detected, offered or written, and it all comes back once they agree.
- Data from earlier versions, which noted no owner, is tied to what the shortcut opens when the plugin starts.
- A program that isn't there and was never seen (a card taken out), a link leading nowhere, or a shortcut that is gone: nothing is written or offered until it's known,
  and nothing changes hands.
- The same install, whose data stays: the same program, also by another path, or the very same file moved within its drive (the old path is
  gone, and inode, size and date are the same). The same name, size and date aren't enough (two games may ship one
  engine), and neither is being in the shortcut's own prefix: it's the shortcut's, whatever it opens.
- Programs that share the prefix also share its folders. A settings file as the program before left it is still that
  program's: not detected, offered to a profile or written for the new one until something rewrites it. The same holds
  on the way back.
- Kept with the shortcut whatever it opens: its original launch options.
- What's learned late isn't written in another game's entry. What a session or the panel says is worked out by steps, some in other threads, and the shortcut may change hands between any two of them.
  Every change of `tune.json` (`_update_tune`) is given whose data it was (`_standing`) before what it goes by was read, and asks again with `_INSTALLS_LOCK` and its own lock taken, in the order a
  change of hands takes them, right up to the write. Another game's by then, or not known to be the same one (a file cut half way, options nobody knows): nothing's asked, written nor told.
  If the first game is back by then, it's its session and its entry, and it's written there (`tests/test_tune_hands.py`).
  - What the panel works out (`set_panel_state`, `game_state`'s observations) was read before it gets here, so it says whose it was: `get_game` gives `whose`, that tells one game from another and nothing of the
    program, and it comes back with it. Of another game, or with a shortcut that doesn't say, nothing's kept.
    `game_state` says whose its answer is too: the panel (`src/looks.ts`) shows and announces only the answers to its newest look, of the game whose data are on screen, and if it's another's it loads them again, until they're in.
    With another game's data under the same id, what was chosen, shown or half saved goes, as with another id.
  - What's read for the panel in several steps (`get_game`, and what else a view shows, `Plugin.look` with `LOOKS`) is all of one game. `_held` is taken before and after: how many times the data have changed hands, whose they are and
    when Steam last wrote its file; so B in the middle is seen though it's A again at the end. If it isn't the same, everything is read again, `READ_TRIES` times at most, and then nothing of anybody's is told
    (`unsteady`; the panel asks again, `STEADY_TRIES` times, and keeps what it had, or says it with a way to try again). The same when what's
    under the id can't be put away (`_not_its_own`), unless nothing's been moved and it opens the one it had. Slow facts kept for a while (`_probe`) are kept with whose they were. No lock is held meanwhile. `look` is told whose the view is: another's by then, it gets nothing and its data are loaded again.
  - What the player asks for on a game's view goes through one door (`Plugin.order`, `src/orders.ts`) with the `whose` that view had: in a dialog, the one it was opened with; in something of several steps
    (Optimize, a restore and its FPS limit), the same in all of them, and once one is refused no other is even asked. `ORDERS` has every one there is. Another game's by now, a view that doesn't say, or a shortcut not
    known to open the same: nothing's done, it stops there, and the data are loaded again. What's said (`src/orders.ts`, `saidOf`) is whether it's been seen that the shortcut opens another game (`changed`) or it can't be confirmed which (`unknown`),
    and what the press had already kept in the game before, or to check its settings when that isn't known; never that nothing changed. ("Search now" is the player's word on which game it is: it only needs the view to be of the right one.)
    It's looked at again where the order had to wait: with the game's file lock, that a change of hands also takes, held until it's done (`held`; an asyncio lock: no thread's lock is ever held over an `await`), or by
    the order's own checks right before what it writes (`own`). What an order leaves running (a queue, "Learn this game", a research) goes on by its own checks.
    What the panel does itself outside the backend (Steam's launch options and tool, Power Control's limit) is asked right before (`view_stands`): between that answer and Steam's or Power Control's own write there's nothing to hold.
    (`tests/test_late_clicks.py`, `tests/frontend/orders.test.ts`)
  - Graphics that wait for the close go on waiting while a change of hands can't be ended (`_write_queued`, `cut_short`), whoever tries to write them: a close, the plugin's start or a look. That isn't a failure.
  - A game's original values (`_baseline`) are kept only if it's been the same one from before its file was read until they're written. The file's place is
    fixed once, links followed, and has to be in the very folder of the program noted as its own (a Steam game's folder and a prefix: with no link, or where they were seen to lead; its folder in the home is never a link, though what it's in may be); no link on the way may have been changed meanwhile, though it's back (`_links_on`); and the file that's really opened has to be that one, for a link may lead elsewhere only for a moment. `_INSTALLS_LOCK` is only taken there if it's free: whoever reads them may have one that comes after it.
    What's read otherwise isn't told either: it's read again, `READ_TRIES` times at most (`_its_text`; whoever shows, compares, captures or works out from a settings file reads it by `_own_text`), and then it isn't known: nothing's proposed nor shown by it, and a capture or an Optimize is refused, never taken for a file that's missing. The copy taken before a write is of the very file that was checked (`filesafe.backup`, `real`), kept under the path's own name; it must hold what the change was worked out from (`was`), and `commit` compares it with what it's about to replace before anything's written. `_held` has the links on the program's way.
    Not kept, they're read again the next time, from the game's first copy if it's been optimized by then (`tests/test_late_leftovers.py`).
  - `_update_tune` looks at whose it is once, without waiting: if Steam is writing its file at that very moment, that session's improvement stays as new, or its offer isn't taken back, until the next one that says the same.
  - Two changes of hands within one reading (A → B → A in Steam while a file is read) aren't told from none where something is written; what's read for the panel does tell them.

### A format this version doesn't know (R)

A profile, what was found by searching or what the player captured may come from another version, or be written by hand, and say a format there's no reader for, or none. The backend stopped as the
game opened (`KeyError`), and the panel said its graphics were ready to be written.

- **It's left out as it's read** (`_only_what_it_can`, `_load_discovered`, `_load_captures`), so that nothing further on is given a format it doesn't know, nor a list where there'd be a name. No general
  exception is caught for it: what's asked is whether it can be read (`_can_read`: which file, in a known format) and written (`_can_write`: file, key, format and value).
- **It's said**: `profile["unsupported"]`: `{"file", "where", "goals"}`. What it can do with its graphics is said with the words there were: "a format I can't read" for the file, and "I can't change it: you decide it in its menu" for a priority
  that has part of it unknown. In that last case the graphics section of the panel still counts it as one to be learned ("0 of N known"): saying it there is a change of the screens, for later.
- **"unsupported" is worked out each time**: what a file says in it isn't believed.
- **No word of its priorities isn't the same as a word that isn't one.** With none said they're filled in by themselves, as ever. With something else in their place, empty or null too, none is: it says something of
  them, and nobody knows what. The same with its file, but for a null, that shipped profiles use to say there's none.
- **What goes along with it** (names, menus) of another shape is as if it weren't there, and so are watts or FPS that aren't a number. But not `not_in_menu`: without knowing which settings the game
  hides, none is written, but for what the player captured.
- **A priority is written whole or not at all.** With one of its settings unknown, none of it is, and it isn't filled in with others, learned ones included. The other priorities are as they were. If the player had
  captured that priority, and it can be written, it's the player's that's used.
- **What's of the very file that can't be read isn't written as if it were of another kind**, whatever its settings say and by whatever name or link they reach it; whether it's the profile that says that file or a search
  that had found it. What's of another file, in a known format, is.
- **With a known format and no list of its settings** it's read and optimized as ever: each setting of a priority says its own. What's worked out from that list isn't: neither the priorities nobody wrote nor
  Unreal's, whose section only the list says. In what was found by searching, that always says it, its absence is another version's.
- **Nothing else is looked for in its place**, opening, closing nor from the panel: it was found, and it can't be read. The player can still ask to search again.
- **What another version found, captured or wrote stays in its file.** What it wrote and can't be read back isn't said to have changed, nor to be as it was left, not even with the rest looked at.
- **The rest of the game goes on**: the session, its FPS and its watts, the limits, the history and the way back to an earlier copy. Of its graphics, resolution and whole print nothing's said, so it's proof of nothing.
- **With a version, or a profile, that can be read it's all back.** But graphics that were waiting for the game to close, if they can't be written then, aren't kept waiting: as with any other order that can't be done.

## 5. Limits

- Unity's native `prefs` file (a format of its own) and games inside Heroic, Lutris or Flatpak, whose prefix Steam
  doesn't manage. Numeric levels without a known scale stay manual.
- A store's installer and the store it installs are two programs: what was applied before the shortcut was pointed at
  the store waits with the installer. So does a shortcut's game moved to another drive.
- A folder replaced by another real one at the same path (no link), as when Steam reinstalls a game, is the game's.
- While a shortcut waits for confirmation, the panel shows the reason only when an action is tried. A notice of its own
  needs a design first. Its priority, FPS target and other choices wait too: they can't be changed until it's known which game they're for.
- A `shortcuts.vdf` that stays cut or empty, in any account, keeps every shortcut waiting. The message says so, and
  Steam writes the file again when that account changes a shortcut.
- An unknown but harmless option (`-modern`) makes a shortcut wait once, and "Search now" leaves its earlier copies put
  away until the option is removed.
- Another program put at the same path (a script edited, a file replaced) is taken for an update.
- If a shortcut changes during preset learning, the original stays with its game. It's put back when the plugin starts
  or learning runs again with the shortcut as it was, not by just looking at the game.
- An updated program with another file name (`Game-1.0.AppImage`, `Game-1.1.AppImage`) counts as another program: its
  data waits in the box of the old one. So does one updated by sending a link (`current`) to a new file.
- After moving a shortcut's game to another folder, its copies refuse to go back to the old one.
- A shortcut that opens a script never gets a place in the home folder, even one the index names: only its name would
  say it's its own.
- A shortcut whose folder isn't named as its program or itself gets no install folder. Its prefix is still searched.
- A Windows program with the profile's exact name and a settings file that fits gets the profile, whatever folder it is
  in: there is no more evidence of its edition than that.
- A game whose real settings are in a saves folder the index doesn't name is found only by Learn; before U4 it was
  found by searching.
- `SteamGameId` as the way to see a native shortcut running was checked on a ROG Ally X with a test program ([F2](F2.md)),
  not with a real game.
- Comparisons of two power limits belong to a game too, and stay in `trials.json` ([F2](F2.md#the-fixes)).
