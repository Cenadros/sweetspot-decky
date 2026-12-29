<div align="center">

<img src="assets/logo.png" alt="SweetSpot" width="160">

# SweetSpot

**The sweet spot for every game on your SteamOS handheld: the best graphics settings for the FPS and battery you want.**

[![License: GPL-3.0](https://img.shields.io/github/license/Cenadros/sweetspot-decky)](LICENSE)
[![Latest release](https://img.shields.io/github/v/release/Cenadros/sweetspot-decky)](https://github.com/Cenadros/sweetspot-decky/releases)
[![Downloads](https://img.shields.io/github/downloads/Cenadros/sweetspot-decky/total)](https://github.com/Cenadros/sweetspot-decky/releases)
[![Decky Loader](https://img.shields.io/badge/Decky%20Loader-plugin-1a9fff)](https://github.com/SteamDeckHomebrew/decky-loader)

**English** · [Español](README.es.md)

<img src="assets/cover.png" alt="SweetSpot in the Quick Access menu" width="800">

</div>

SweetSpot is a [Decky Loader](https://github.com/SteamDeckHomebrew/decky-loader) plugin that works out, game by game,
the optimal graphics settings for your handheld and applies them with one button, together with the power limit and
the FPS limit. You choose a priority (Battery, Balanced or Quality) and an FPS target; SweetSpot shows your settings next
to the optimal ones and learns from your sessions to improve them. It ships tested profiles for a few games;
for the rest it reads the game's own settings file and learns its options on your handheld.

**It never changes anything on its own.** Everything is a suggestion until you press "Optimize", and you can always go back.

> [!NOTE]
> This page describes the code in `main`, which is ahead of what you can install. The latest published version is **0.1.6**: it
> has neither the summary nor the diagnosis explained below, and it differs in other things, privacy included. For that version, read
> [its own page](https://github.com/Cenadros/sweetspot-decky/blob/v0.1.6/README.md); what has changed since is under *Unreleased* in the
> [changelog](CHANGELOG.md).

> [!WARNING]
> SweetSpot asks Decky to run as **root**, only so it can set the power limit on ASUS handhelds when SteamOS can't.
> Right after starting, the whole plugin drops back to your normal user except for a minimal helper that can only
> write the power limits. Details in [Permissions](#permissions).

## Contents

- [Features](#features)
- [Reading the first screen](#reading-the-first-screen)
- [Your games and the label on their page](#your-games-and-the-label-on-their-page)
- [Non-Steam games](#non-steam-games)
- [The diagnosis](#the-diagnosis)
- [Screenshots](#screenshots)
- [Supported handhelds](#supported-handhelds)
- [Installation](#installation)
- [Uninstalling](#uninstalling)
- [Permissions](#permissions)
- [Privacy](#privacy)
- [Development](#development)
- [Credits and license](#credits-and-license)

## Features

- **Optimal graphics per game**: a table with each setting as you have it and its optimal value for your handheld.
  "Optimize" writes them into the game's own config file, after a backup; "Restore my settings" brings yours back.
  Games without a built-in profile are learned on the device. If the game is
  open, the graphics are written when you close it.
- **AI research (experimental, off by default)**: in Advanced settings, at the end of "Your games", you can turn on an
  optional research that asks your own [Claude Code](https://claude.com/claude-code) what a game's graphics settings
  mean. It only runs when you ask
  on one game, and its proposal goes through the same checks and the same "Optimize" as any other. SweetSpot works
  fully without it, without Claude and without internet. See [Privacy](#privacy).
- **Priority and FPS target, per game**: Battery (fewest watts), Balanced (good image, moderate use) or Quality (best
  image), with Automatic FPS (40 for Battery and 60 for the others, or 30 and 40 on screens under 90 Hz; some games
  start from a figure of their own) or any target from 20 up to the screen's refresh rate.
- **Power and FPS limits** saved in Steam's own per-game performance settings. On the Steam Deck the screen's refresh
  rate is asked of Steam only along with that FPS limit: a multiple of the FPS, when the screen has one (25 FPS → 50 Hz), so that motion can
  be smooth. It isn't guaranteed: the screen may end up at another rate.
- **Learns from your sessions**: after two similar sessions it suggests one small change, such as lowering a
  setting or adding watts. It also says when the processor, not the graphics, is what holds a game back, and offers a lower FPS
  target it does reach.
- **In-game warnings**: FPS below the target for a few minutes (the panel then shows what to change), high
  temperature or low battery.
- **Measure**: FPS against your target, power draw and temperature of every session. (How long a full battery would last, estimated, is in Optimize.) It can
  also compare two power limits in the same scene: SweetSpot lowers the game's limit for one session only and checks
  yours is back afterwards.
- **Compatibility**: recommended Proton version and launch options, and a warning when a Proton version makes the game crash.
- **A summary first**: your goal, how the game is doing, what to do next and why. See [Reading the first screen](#reading-the-first-screen).
- **Your games at a glance**: every game's state in the panel, and a label on each game's page.
- **A diagnosis on your own screen**: a summary of your games and measurements without their names, that you can copy if you want. See [The diagnosis](#the-diagnosis).
- **English and Spanish**, following Steam's language.

## Reading the first screen

The "Optimize" tab opens with a summary of four lines. It has been tried with made-up games only: it still has to be checked on a real handheld.

- **Goal**: the priority and the FPS you're after. "(automatic)" means that SweetSpot picks the FPS; without it, the number is yours.
- **State**: how the game stands against that goal. The words are in the table [below](#your-games-and-the-label-on-their-page).
- **Next**: the one thing worth doing now. It names a button further down, asks you to play, or says there's nothing to do. It never
  presses anything for you.
- **Why**: what that's based on. If your sessions don't prove anything yet, it says so instead of guessing.

**What counts as evidence.** Having the settings in place doesn't show that the game runs well; your sessions do. SweetSpot only
calls a goal met when the last two sessions played the same way agree: the same priority and FPS target, version of the game, graphics, resolution, limits,
console, screen and charger. One good session isn't enough. Play 10 minutes or more each time, and if you change any of that in between, it starts
again. With frame generation on, or if the resolution can't be read, nothing is proven.

"See the data" opens the detail:

- **Measured** and **The last one**: the FPS of up to your last two sessions that count, and when the last one was.
- **Source**: whether those sessions were played with the game set up as it is now, or that isn't known.
- **Recommended power**: how sure those watts are. "Proven in your sessions" is the strongest. "Learned from your sessions" comes from how you play;
  "from the game's profile, not checked here" and "an estimate" are starting points, not results.
- What SweetSpot doesn't change in that game, and what you set by hand.

## Your games and the label on their page

With no game selected, the panel shows "Your games". Each game has the same state there, in its panel and in the label on its library
page; the label shows only "SweetSpot" while there's nothing to say about that game.

| State | What it means for you |
|---|---|
| **Optimized** | All that SweetSpot can set is in place, and two of your sessions show that it holds the goal |
| **Applied · not checked** | It's in place. Your sessions don't prove it yet: play |
| **Already configured** | The game already had the recommended values. How it runs isn't proven either |
| **Not optimized yet** | There's something to apply, or the game has to be opened once first |
| **Improvement available** | Your sessions suggest a change |
| **Application pending** | You accepted it. It's written when the game opens or closes, or when Steam confirms it |
| **Goal not reached** | Your last two sessions, with the game set up as now, fall short |
| **Incomplete** | Part of it couldn't be applied; the game's panel says which |
| **Measure only**, **Measuring to be known** | SweetSpot can't change anything there; at most it measures |
| **Analysing** | Something still has to be looked at |
| **No functions available** | It can neither change nor measure anything in that game |
| **Not checked** | SweetSpot can't tell its state right now. Open the game's panel |

The four figures above the list are a guide, not a total: "optimized", "Need attention" (goal not reached or incomplete), "to optimize"
(improvements too) and "Not checked" (in place but unproven, or unknown). A game that's waiting, for instance, is in none of them.

## Non-Steam games

Shortcuts you added to Steam work too, with less:

- **Graphics and measuring**, as in any other game, if SweetSpot finds its settings file and your handheld reports the figures.
- **FPS limit**: not available. Steam has no per-game settings for them that SweetSpot can write.
- **Power limit**: only if the Panel de Control plugin sets it, or SweetSpot's helper on some ASUS
  handhelds. Not through Steam.
- **If you change what a shortcut opens**, SweetSpot treats it as another game: what it knew of the one before isn't shown as the new one's. While it
  can't tell which game it is, it stays in the list as "Not checked" and nothing else is said of it.

## The diagnosis

"See the diagnosis", at the end of "Your games", shows on your screen what SweetSpot knows as a whole: its version, the console's model, how many games
are in each state, what can be set and measured, and the middle values of your sessions. "Exact content" is the same, as SweetSpot reads it. It's
prepared only when you press it. Like the summary, it still has to be checked on a real handheld.

What to bear in mind when reading it:

- It has **no game names, paths or accounts**. With very few games or sessions, though, a figure may still say something of one of them, so
  look before you show or paste it.
- It covers up to 1000 games and your last 1000 sessions. With fewer than 5 sessions it gives no middle value, only how many there are.
- It counts and summarises; it doesn't find the cause of a problem or change anything. "In doubt, not used" and "Unknown data, or left aside" are
  what it couldn't count on, not faults.
- **A non-Steam shortcut that may open another game by now is left out**, with its sessions: only how many they were is counted, among the "Unknown data, or
  left aside". Open that game's panel, and once it's clear whose the data are, the next diagnosis counts it again, with its own data.

**Copying it.** Seeing it doesn't copy anything. For that there's a second button, "Copy the diagnosis", at the end of the text:

- It copies exactly the text under "Exact content", and nothing else. It isn't kept in a file or sent: where you paste it is up to you.
- **It replaces what's in the clipboard**, and SweetSpot can't bring that back.
- Once copied, other programs can read it, and the desktop may keep a history of what's copied.
- **It may not work.** If the clipboard can't be used or doesn't allow it, SweetSpot says that it isn't copied. If it can't tell whether it was copied, it says so too:
  the clipboard may have changed, so check when you paste it.
- Whether Steam lets SweetSpot use the clipboard still has to be checked on a real handheld.

## Screenshots

These are from before the summary, so the "Optimize" tab doesn't show it yet.

<table>
  <tr>
    <td align="center"><img src="assets/screenshots/en/optimize.png" alt="Optimize" width="200"><br><sub><b>Optimize</b> tab: the priority; "reaches 56" is the measured average</sub></td>
    <td align="center"><img src="assets/screenshots/en/graphics.png" alt="Graphics" width="200"><br><sub><b>Graphics</b> (Optimize tab): every setting at its optimal value</sub></td>
    <td align="center"><img src="assets/screenshots/en/measure.png" alt="Measure" width="200"><br><sub><b>Measure</b> tab: your sessions at the current target, battery life</sub></td>
    <td align="center"><img src="assets/screenshots/en/compat.png" alt="Compatibility" width="200"><br><sub><b>Compatibility</b> tab: Proton and stability</sub></td>
    <td align="center"><img src="assets/screenshots/en/list.png" alt="Your games" width="200"><br><sub><b>Your games</b>, with no game selected</sub></td>
  </tr>
</table>

<p align="center"><img src="assets/screenshots/en/library.png" alt="Label on the game page" width="350"><br>
<sub>SweetSpot's label on the game page</sub></p>

## Supported handhelds

- **ASUS**
  - ROG Ally X: tested daily.
  - ROG Ally: should work (same `asus-armoury` TDP interface), untested.
- **Valve**
  - Steam Deck LCD: tested on a real unit, in gameplay (STAR WARS Episode I Racer: 60 FPS at about 9 W; at 47 FPS the screen runs at 47 Hz).
  - Steam Deck OLED: should work the same way (90 Hz screen), untested.
- **Other SteamOS handhelds** (Legion Go, MSI Claw…): untested. Graphics, measurements and the FPS limit don't
  depend on the model; the power limit works only where SteamOS can set it.

Requirements: SteamOS (Game Mode) and [Decky Loader](https://github.com/SteamDeckHomebrew/decky-loader).

## Installation

SweetSpot is not in the Decky store: it is installed from its [GitHub releases](https://github.com/Cenadros/sweetspot-decky/releases/latest),
straight from the handheld. It needs [Decky Loader](https://decky.xyz): if you don't have it, install it first (in
Desktop Mode, open decky.xyz in the browser, download the installer, run it and go back to Game Mode).

1. Press the `···` button (Quick Access menu), open Decky's tab (the plug icon), press the gear at the top right,
   then *General*, and turn on **Developer mode**. It is safe to leave on; turning it off only hides the next tab.
2. In Decky's settings, open the new *Developer* tab. Under *Install Plugin from URL*, select the **URL** field
   (the on-screen keyboard opens) and type this address exactly, capitals and all:

   ```
   https://github.com/Cenadros/sweetspot-decky/releases/latest/download/sweetspot.zip
   ```

   Typing it is easier in Desktop Mode: open this page in the browser, copy the address and paste it into a note
   or straight into Decky with Steam running.
3. Press *Install* (on the *Install Plugin from URL* row). Decky first warns that SweetSpot is a third-party plugin
   (not reviewed by Decky's team): *Continue* unlocks after a few seconds the first time; choose it. Then Decky asks whether to install
   SweetSpot: choose *Install*. After a few seconds SweetSpot appears
   in Decky's plugin list. If Decky shows an error, the address was mistyped or the handheld has no internet.
4. Open the Quick Access menu again: SweetSpot is in Decky's tab.

If the handheld has no internet, download `sweetspot.zip` on another device, copy it to the handheld (USB stick,
microSD card…) and press *Browse* next to *Install Plugin from ZIP File* in the same tab: after the same warning, a
file browser opens to choose it.

**Updating**: SweetSpot tells you itself. When a new version is out, a card under the tabs (and in "Your games")
shows it, with its notes in your language; "Update" downloads it, checks it and hands it to Decky, which asks you to
confirm. It never updates on its own, and not while a game is running. Your settings, your session history and the
backups of your games' settings are kept; SweetSpot backs them up before adapting them to the new version. You can
also install from the same address again, as above.

## Uninstalling

Decky → *Settings → Plugins* → SweetSpot's menu → *Uninstall*. If you applied graphics settings, first use
"Restore my settings" in each game to get your own settings back (it also removes the FPS limit). The power
and FPS limits stay in Steam's per-game performance settings, where you can change them.

Your data (sessions, measurements, and the backups of your settings in `~/homebrew/data/sweetspot/backups`) stays in `~/homebrew/settings/sweetspot` and `~/homebrew/data/sweetspot`;
delete them if you won't reinstall it.

## Permissions

When it starts as root, SweetSpot:

1. only on ASUS handhelds where SteamOS can't set the power limit, launches [`tdp_helper.py`](py_modules/advisor/tdp_helper.py), a helper of about 60 lines that only reads and writes the three
   power limits (`/sys/class/firmware-attributes/asus-armoury/attributes/ppt_*`), as a whole number of watts and
   within the minimum and maximum reported by the system itself;
2. gives your user back ownership of its folders and **stops being root** for everything else: game files,
   Steam configuration, gamescope.

## Privacy

SweetSpot doesn't send your data anywhere. It only looks up:

- **ProtonDB** (`protondb.com`), for each game's compatibility rating;
- **GitHub releases**, when SweetSpot starts or when you check, to tell you about new versions of SweetSpot. It only reads the
  list of releases; turn it off with "Tell me about new versions" in "Your games".

[The diagnosis](#the-diagnosis) is prepared on the console and shown on your screen: SweetSpot doesn't keep or send it. It only leaves that screen if you
press "Copy the diagnosis": then it's in the console's clipboard, where other programs may read it.

Where each game stores its settings comes from an index of the [Ludusavi manifest](https://github.com/mtkennerly/ludusavi-manifest)
(MIT licence) bundled in the package when it is built: SweetSpot doesn't download it. Without it SweetSpot still
works, and finds the settings file of fewer games.

**AI research** is experimental and off. You turn it on in Advanced settings, at the end of "Your games", after a
notice of what it sends. Turning it on sends nothing. It only runs when you ask on a game, one game
at a time, after going through the full list of what will be sent, every value; if the game's settings change meanwhile, nothing is sent. Your own
Claude Code (installed and signed in on the handheld, in a safe mode limited to web search, in an empty folder)
receives the game's name and engine, the handheld model and only the graphics settings SweetSpot recognises, by their
short name and with simple values: numbers, on/off, registry numbers, or a word only when it is a known graphics
option (like "High") or one a checked profile of the game lists. Settings that look like names, accounts, emails, IP
addresses, paths or IDs, and free text, are left out; SweetSpot doesn't send your Steam account, saved games, history
or measurements. Claude Code may add data of its own. It goes to Anthropic under your Claude account and its terms,
and uses your plan's quota (or is billed to your API key). Turning it off stops a research in progress and drops its
answer; you can delete the proposals it saved, and a profile of your own one replaced comes back. A hidden `ia_local`
file from development builds no longer turns it on.

## Development

You need Node.js and [pnpm](https://pnpm.io) v9.

```bash
pnpm i
pnpm run build             # builds the frontend into dist/
bash scripts/package.sh    # creates out/sweetspot.zip
```

`scripts/actualizar.sh` builds and installs on the handheld in one step (needs Steam with CEF debugging enabled on
port 8080); `--host NAME` installs on another handheld over SSH (key auth). Per-game profiles live in [`profiles/`](profiles); UI texts are in [`src/i18n/`](src/i18n) and backend
messages in [`py_modules/advisor/i18n.py`](py_modules/advisor/i18n.py). Design notes and test logs are in [`docs/`](docs).
Tests: `python3 tests/test_<name>.py` (plain scripts, no pytest). Releases: [`docs/RELEASING.md`](docs/RELEASING.md) and
[`CHANGELOG.md`](CHANGELOG.md).

## Credits and license

- [Decky Loader](https://github.com/SteamDeckHomebrew/decky-loader) and its
  [plugin template](https://github.com/SteamDeckHomebrew/decky-plugin-template) (BSD-3-Clause).
- [Ludusavi Manifest](https://github.com/mtkennerly/ludusavi-manifest) and [ProtonDB](https://www.protondb.com).

SweetSpot is released under the [GPL-3.0](LICENSE) license.
