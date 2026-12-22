# U4 · Finding native and external games' settings without the author's IDs

Design, written before the code. Backend only: no new screen, button or state. A search that finds nothing or can't
tell two files apart ends as it does today (nothing is written).

Points marked (R) were changed after the first implementation's blind review; `tests/test_installs.py` has a case for each.

## 1. Which install this is

| Install | Install folder | Platform |
|---|---|---|
| Steam game | its app manifest | the programs in the folder, read by their header: ELF = `native`, PE `.exe` = `windows`, otherwise unknown |
| Non-Steam shortcut | the folder of the program it opens (`shortcuts.vdf`), only if everything says it is that game's own | the header of that program |

A Windows program next to a Linux one of the same name (`Game.exe`, `Game.bin.x86_64`: .NET games) is a native build (R).

A shortcut's folder is used only when it is **named as the program or the shortcut** (R), and never when the program
isn't ELF or PE (scripts, launch commands), the folder is a container (home, Games, Downloads, bin...) or hidden, it is
in a Steam library, it holds another game (a Steam library, or a subfolder with a program of its own name) (R), or
another shortcut opens a program in it, the same one included (an emulator with two games) (R). Two Steam accounts that
disagree about a shortcut's program: no folder.

An unknown platform with no Proton prefix is settled by playing: Proton always creates the prefix, so a game played for
a minute or more that still has none is native, and that is remembered (`installs.json`) (R). Before that, only the
places the index names are looked at. A game that later has a prefix is judged again.

## 2. Where a native game's settings are looked for

Its install folder and, by exact name (letters and digits only), these folders. The home folder is never walked.

- `~/.config/<name>`, `~/.local/share/<name>`, `~/.<name>`
- Unreal: `~/.config/Epic/<name>`; Godot: `~/.local/share/godot/app_userdata/<name>`
- Unity: `~/.config/unity3d/<company>/<product>`, both read from the game's own `app.info`
- the places the settings index knows for that game, also in visible folders or directly in the home folder (R), and
  Steam's `userdata/<account>/<app id>` for its own app id

`<name>` is the manifest's name or folder, the Unreal project's, or the program's when it is the only native one at the
top of the folder (R: a bundled tool's name leads to another program's settings). Generic names (game, launcher,
start...) identify nothing. If another install that may be native answers to the same name, those folders are not used:
they can't be told apart.

A Windows game never gets a native folder, and one that was never opened is not searched: what its folder has then are
the files it ships.

## 3. What is never taken

- templates, defaults and backups (00B), and now files in a saves folder or named as a save, unless the index names
  that exact file (not just its folder) (R). Learn takes one only when nothing else changed and its name says settings;
- links that leave the folder being searched, or a game's folder that is itself a link in the home folder;
- two files nothing tells apart (00B's rule, now with native folders too).

The same selection (`_search_scope`) is used when the game is looked at, opened, closed, and in Learn. Every way of
writing checks again that no link leads out of the game's folder: Optimize (which also checks the file is still this
install's), Restore and learning the game's presets (R).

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

A shortcut that starts opening another program is another game: what was detected, captured, edited, learned and queued
for it is set aside (R). Its copies stay, each names the file it came from. The same program in another folder is the
same game.

## 5. Limits

- Unity's native `prefs` file (a format of its own) and games inside Heroic, Lutris or Flatpak, whose prefix Steam
  doesn't manage. Numeric levels without a known scale stay manual.
- A shortcut whose folder isn't named as its program or itself gets no install folder. Its prefix is still searched.
- A Windows program with the profile's exact name and a settings file that fits gets the profile, whatever folder it is
  in: there is no more evidence of its edition than that.
- A game whose real settings are in a saves folder the index doesn't name is found only by Learn; before U4 it was
  found by searching.
- `SteamGameId` as the way to see a native shortcut running comes from how Steam is known to start games. It hasn't
  been checked on a console.
