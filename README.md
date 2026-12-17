<div align="center">

<img src="assets/logo.png" alt="SweetSpot" width="160">

# SweetSpot

**The sweet spot for every game on your SteamOS handheld: FPS, battery and temperature, in balance.**

[![License: GPL-3.0](https://img.shields.io/github/license/Cenadros/sweetspot-decky)](LICENSE)
[![Latest release](https://img.shields.io/github/v/release/Cenadros/sweetspot-decky?include_prereleases)](https://github.com/Cenadros/sweetspot-decky/releases)
[![Downloads](https://img.shields.io/github/downloads/Cenadros/sweetspot-decky/total)](https://github.com/Cenadros/sweetspot-decky/releases)
[![Decky Loader](https://img.shields.io/badge/Decky%20Loader-plugin-1a9fff)](https://github.com/SteamDeckHomebrew/decky-loader)

**English** · [Español](README.es.md)

<img src="assets/cover.png" alt="SweetSpot in the Quick Access menu" width="800">

</div>

SweetSpot is a [Decky Loader](https://github.com/SteamDeckHomebrew/decky-loader) plugin that tells you, game by game,
which settings to use and applies them in one click: graphics settings, Proton version, launch options, TDP and FPS
limit. It measures how each game runs while you play and refines its recommendations with your own data.

**It never changes anything on its own.** Everything is a suggestion until you press "Optimize", and you can always go back.

> [!WARNING]
> SweetSpot asks Decky to run as **root**, only so it can change the TDP. Right after starting, the whole plugin
> drops back to your normal user except for a minimal helper that can only write the power limits. Details in [Permissions](#permissions).

## Contents

- [Features](#features)
- [Screenshots](#screenshots)
- [Supported handhelds](#supported-handhelds)
- [Installation](#installation)
- [Uninstalling](#uninstalling)
- [Permissions](#permissions)
- [Privacy](#privacy)
- [Development](#development)
- [Credits and license](#credits-and-license)

## Features

- **Per-game priority and FPS target**: Battery, Balanced or Image, plus Automatic FPS or any FPS target you choose (20 up to the screen's refresh rate). The same FPS can be played with fewer watts or a better image.
- **What do you want? Can it?**: pick the FPS you want and how many hours of battery, and SweetSpot tells you whether
  it's possible based on what it has measured, and with which profile.
- **Real graphics settings**: it edits the game's own config file, with a backup and "Restore backup".
- **Recommended Proton and launch options**, plus a warning if a Proton version makes the game crash.
- **FPS limit** while you play (gamescope): smoother frame pacing and lower power draw.
- **Session tracking**: FPS, power draw and temperature of every session, and profile comparison by FPS per watt.
- **TDP lab**: with the game running, it lowers the TDP step by step to find the minimum that keeps your FPS target.
- **Estimated battery life** per profile, using your real battery.
- **In-game alerts**: FPS below target, high temperature, or battery that won't last.
- **Button on the game page** showing the applied profile.
- **English and Spanish**, following Steam's language.

## Screenshots

<table>
  <tr>
    <td align="center"><img src="assets/screenshots/en/profile.png" alt="Profile" width="200"><br><sub><b>Profile</b>: what you want and whether it's possible</sub></td>
    <td align="center"><img src="assets/screenshots/en/power.png" alt="Power" width="200"><br><sub><b>Power</b>: TDP and battery life</sub></td>
    <td align="center"><img src="assets/screenshots/en/measure.png" alt="Measure" width="200"><br><sub><b>Measure</b>: sessions and TDP lab</sub></td>
    <td align="center"><img src="assets/screenshots/en/game.png" alt="Game" width="200"><br><sub><b>Game</b>: Proton and stability</sub></td>
  </tr>
</table>

<p align="center"><img src="assets/screenshots/en/library.png" alt="Button on the game page" width="260"><br>
<sub>Button on the game page: applied and verified profile</sub></p>

## Supported handhelds

- **ASUS**
  - ROG Ally X: tested daily.
  - ROG Ally: should work (same `asus-armoury` TDP interface), untested.
- **Valve**
  - Steam Deck LCD: tested on a real unit, in gameplay (Ep I Racer on battery: steady 60 FPS at about 9 W).
    Steam keeps control of the wattage: SweetSpot recommends it and tells you where to set it in Steam's
    Performance menu.
  - Steam Deck OLED: should work the same way (90 Hz screen), untested.
- **Other handhelds** (Legion Go, MSI Claw…): in development. Recommendations, measurements and the FPS
  limit don't depend on the model; TDP control is ASUS-only for now.

Requirements: SteamOS (Game Mode) and [Decky Loader](https://github.com/SteamDeckHomebrew/decky-loader).

## Installation

SweetSpot is not in the Decky store: install it from the [Releases](https://github.com/Cenadros/sweetspot-decky/releases).

1. In Decky, open *Settings → General* and turn on **Developer mode**.
2. Download `sweetspot.zip` from the latest release.
3. In Decky, *Settings → Developer → Install plugin from ZIP* and pick the file.
4. Open the Quick Access menu (`···` button): SweetSpot has its own tab.

## Uninstalling

Decky → *Settings → Plugins* → SweetSpot's menu → *Uninstall*. If you applied graphics settings, first use
"Restore backup" in each game to get your own settings back.

Your data (sessions, measurements, settings backups) stays in `~/homebrew/settings/sweetspot` and `~/homebrew/data/sweetspot`;
delete them if you won't reinstall it.

## Permissions

When it starts as root, SweetSpot:

1. launches [`tdp_helper.py`](py_modules/advisor/tdp_helper.py), a helper of about 60 lines that only reads and writes the three
   power limits (`/sys/class/firmware-attributes/asus-armoury/attributes/ppt_*`), as a whole number of watts and
   within the minimum and maximum reported by the system itself;
2. gives your user back ownership of its folders and **stops being root** for everything else: game files,
   Steam configuration, gamescope.

## Privacy

SweetSpot doesn't send your data anywhere. It only looks up:

- **ProtonDB** (`protondb.com`), for each game's compatibility rating;
- the **Ludusavi manifest** (GitHub), to know where each game stores its settings.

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

## Credits and license

- [Decky Loader](https://github.com/SteamDeckHomebrew/decky-loader) and its
  [plugin template](https://github.com/SteamDeckHomebrew/decky-plugin-template) (BSD-3-Clause).
- [Ludusavi Manifest](https://github.com/mtkennerly/ludusavi-manifest) and [ProtonDB](https://www.protondb.com).

SweetSpot is released under the [GPL-3.0](LICENSE) license.
