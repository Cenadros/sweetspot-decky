# Changelog

All notable changes to SweetSpot. Versions follow [Semantic Versioning](https://semver.org/); each section below
is published as the notes of its GitHub release (see [docs/RELEASING.md](docs/RELEASING.md)).

## [Unreleased]

First public release.

### Added

- Optimal graphics per game: each setting as you have it and its optimal value for your handheld, written into the
  game's own config file after a backup, with "Restore my settings" to bring yours back.
- Games without a built-in profile are learned on the device; "Research this game" can prepare one with Claude
  (optional).
- Priority (Battery, Balanced, Image) and FPS target per game, with Automatic FPS.
- Power and FPS limits saved in Steam's own per-game performance settings; on the Steam Deck the refresh rate follows
  the FPS.
- Learning from sessions: one small suggested change after two similar sessions, and a lower FPS target when the
  processor holds a game back.
- In-game warnings for FPS below the target, high temperature and low battery.
- Measure tab: this session live, your sessions at the current target, battery life.
- Compatibility tab: recommended Proton and launch options, and crash warnings per Proton version.
- Your games at a glance, and a label on each game's page.
- English and Spanish, following Steam's language.
